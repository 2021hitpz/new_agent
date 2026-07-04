#!/bin/bash
# 一键启动全栈：Docker 后端 + 本地 vite 前端 + 自动初始化（register + demo-account）
#
# 用法：
#   bash scripts/dev.sh up         启动全栈
#   bash scripts/dev.sh down       停止全栈
#   bash scripts/dev.sh logs [svc] 查看日志（默认前端；svc=sm/am/worker 等看后端）
set -e

# ──────────────── 定位项目根目录 ────────────────
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$PROJECT_ROOT"

# ──────────────── 常量 ────────────────
AM_URL=http://127.0.0.1:28080
SM_URL=http://127.0.0.1:28081
WORKER_URL=http://127.0.0.1:28082
CONSOLE_DIR=loop-agent-console
LOG_DIR=logs
CONSOLE_PID_FILE="$LOG_DIR/console.pid"
CONSOLE_LOG_FILE="$LOG_DIR/console.log"
CONSOLE_PORT=5173
DEMO_ACCOUNT_NAME="demo-account"
# 关键：SM 在容器内回连 worker，必须用 Docker 主机名而非 127.0.0.1
DEMO_WORKER_URL="http://worker:28082"

mkdir -p "$LOG_DIR"

# ──────────────── 工具函数 ────────────────
# 选择可用的 compose 命令（实际测试，而非仅检查存在性）
# 优先级：docker compose plugin > podman-compose 独立命令 > podman compose 子命令
# 注：podman compose 子命令可能委托给损坏的外部 docker-compose（如空文件），需实测
detect_compose() {
    if command -v docker >/dev/null 2>&1 && docker compose version >/dev/null 2>&1; then
        echo "docker compose"
        return 0
    fi
    if command -v podman-compose >/dev/null 2>&1 && podman-compose version >/dev/null 2>&1; then
        echo "podman-compose"
        return 0
    fi
    if command -v podman >/dev/null 2>&1 && podman compose version >/dev/null 2>&1; then
        echo "podman compose"
        return 0
    fi
    err "未找到可用的 compose 命令（docker compose / podman-compose / podman compose）"
    return 1
}
COMPOSE=$(detect_compose) || exit 1

info() { printf '\033[36m==> %s\033[0m\n' "$*" >&2; }
ok()   { printf '  \033[32m✓ %s\033[0m\n' "$*" >&2; }
warn() { printf '  \033[33m! %s\033[0m\n' "$*" >&2; }
err()  { printf '  \033[31m✗ %s\033[0m\n' "$*" >&2; }

# 轮询等待 HTTP 端点就绪
wait_for_url() {
    local url=$1 name=$2 timeout=${3:-60}
    local elapsed=0
    while [ "$elapsed" -lt "$timeout" ]; do
        if curl -fsS -o /dev/null --max-time 2 "$url" 2>/dev/null; then
            ok "$name 就绪"
            return 0
        fi
        sleep 1
        elapsed=$((elapsed + 1))
    done
    err "$name 在 ${timeout}s 内未就绪 ($url)"
    return 1
}

# 检查 PID 进程是否存活
is_running() {
    local pid_file=$1
    [ -f "$pid_file" ] && kill -0 "$(cat "$pid_file")" 2>/dev/null
}

# 递归 kill 进程树
kill_tree() {
    local pid=$1 child
    for child in $(pgrep -P "$pid" 2>/dev/null || true); do
        kill_tree "$child"
    done
    kill "$pid" 2>/dev/null || true
}

# ──────────────── demo 账号 / session（幂等） ────────────────
ensure_demo_account() {
    local existing_id resp new_id
    # 查找已有 demo-account
    existing_id=$(curl -fsS "$AM_URL/api/v1/accounts" 2>/dev/null \
        | python3 -c "
import sys, json
try:
    for a in json.load(sys.stdin).get('accounts', []):
        if a.get('name') == '$DEMO_ACCOUNT_NAME':
            print(a['id']); break
except Exception:
    pass
" 2>/dev/null || true)
    if [ -n "$existing_id" ]; then
        ok "复用已有 demo 账号 (id=$existing_id)"
        echo "$existing_id"
        return 0
    fi
    # 创建新账号
    resp=$(curl -sS -X POST "$AM_URL/api/v1/accounts" \
        -H 'Content-Type: application/json' \
        -d "{\"name\":\"$DEMO_ACCOUNT_NAME\",\"default_worker_url\":\"$DEMO_WORKER_URL\"}" 2>&1 || true)
    new_id=$(echo "$resp" | python3 -c "import sys,json;print(json.load(sys.stdin)['id'])" 2>/dev/null || true)
    if [ -z "$new_id" ]; then
        err "创建 demo 账号失败: $resp"
        return 1
    fi
    ok "已创建 demo 账号 (id=$new_id, worker_url=$DEMO_WORKER_URL)"
    echo "$new_id"
}

ensure_demo_session() {
    local account_id=$1
    local existing_key resp new_key
    # 查找已有 session
    existing_key=$(curl -fsS "$AM_URL/api/v1/sessions?account_id=$account_id" 2>/dev/null \
        | python3 -c "
import sys, json
try:
    ss = json.load(sys.stdin).get('sessions', [])
    if ss:
        print(ss[0]['key'])
except Exception:
    pass
" 2>/dev/null || true)
    if [ -n "$existing_key" ]; then
        ok "复用已有 session (key=$existing_key)"
        echo "$existing_key"
        return 0
    fi
    # 创建新 session
    resp=$(curl -sS -X POST "$AM_URL/api/v1/sessions" \
        -H 'Content-Type: application/json' \
        -d "{\"account_id\":$account_id}" 2>&1 || true)
    new_key=$(echo "$resp" | python3 -c "import sys,json;print(json.load(sys.stdin)['key'])" 2>/dev/null || true)
    if [ -z "$new_key" ]; then
        err "创建 demo session 失败: $resp"
        return 1
    fi
    ok "已创建 demo session (key=$new_key)"
    echo "$new_key"
}

# ──────────────── vite 前端 ────────────────
start_vite() {
    # 幂等：已在运行则跳过
    if is_running "$CONSOLE_PID_FILE"; then
        warn "vite 已在运行 (pid=$(cat "$CONSOLE_PID_FILE"))，跳过启动"
        return 0
    fi
    # 缺 node_modules 则先安装
    if [ ! -d "$CONSOLE_DIR/node_modules" ]; then
        info "安装前端依赖..."
        (cd "$CONSOLE_DIR" && npm install) > "$CONSOLE_LOG_FILE" 2>&1
    fi
    # 后台启动
    (cd "$CONSOLE_DIR" && npm run dev) > "$CONSOLE_LOG_FILE" 2>&1 &
    local pid=$!
    echo "$pid" > "$CONSOLE_PID_FILE"
    # 轮询等待就绪（最多 15s）
    local elapsed=0
    while [ "$elapsed" -lt 15 ]; do
        if curl -fsS -o /dev/null --max-time 2 "http://localhost:$CONSOLE_PORT" 2>/dev/null; then
            ok "vite 就绪 (pid=$pid, http://localhost:$CONSOLE_PORT)"
            return 0
        fi
        # 进程意外退出
        if ! kill -0 "$pid" 2>/dev/null; then
            err "vite 进程已退出，最近日志:"
            tail -20 "$CONSOLE_LOG_FILE" >&2 || true
            rm -f "$CONSOLE_PID_FILE"
            return 1
        fi
        sleep 1
        elapsed=$((elapsed + 1))
    done
    warn "vite 在 15s 内未响应，可能仍在启动（日志: $CONSOLE_LOG_FILE）"
}

stop_vite() {
    if is_running "$CONSOLE_PID_FILE"; then
        local pid
        pid=$(cat "$CONSOLE_PID_FILE")
        kill_tree "$pid"
        sleep 1
        # 强杀残留
        kill -9 "$pid" 2>/dev/null || true
        ok "已停止 vite (pid=$pid)"
    else
        warn "vite 未在运行"
    fi
    rm -f "$CONSOLE_PID_FILE" 2>/dev/null || true
    # 清理端口 5173 上的孤儿进程
    lsof -ti:"$CONSOLE_PORT" 2>/dev/null | xargs kill -9 2>/dev/null || true
}

# ──────────────── 子命令：up ────────────────
cmd_up() {
    info "启动后端容器..."
    $COMPOSE up -d

    info "等待后端就绪（每服务最多 60s）..."
    wait_for_url "$AM_URL/health" "Account Manager" 60 || exit 1
    wait_for_url "$SM_URL/health" "Session Manager" 60 || exit 1
    wait_for_url "$WORKER_URL/docs" "Worker" 60 || exit 1

    info "注册工具服务器 + Worker..."
    make register

    info "初始化 demo 账号 + session..."
    local account_id session_key
    account_id=$(ensure_demo_account) || exit 1
    session_key=$(ensure_demo_session "$account_id") || exit 1

    info "启动前端 vite 开发服务器..."
    start_vite || exit 1

    echo ""
    echo "═══════════════════════════════════════════════════════"
    ok "全栈已启动"
    echo ""
    echo "  前端控制台:        http://localhost:$CONSOLE_PORT"
    echo "  Demo Session Key:  $session_key"
    echo "  Demo Account ID:   $account_id"
    echo ""
    echo "  查看前端日志:      make dev-logs"
    echo "  查看后端日志:      make dev-logs svc=session-manager"
    echo "  停止全栈:          make dev-down"
    echo "═══════════════════════════════════════════════════════"
}

# ──────────────── 子命令：down ────────────────
cmd_down() {
    info "停止前端 vite..."
    stop_vite

    info "停止后端容器..."
    $COMPOSE down
    ok "已停止全栈"
}

# ──────────────── 子命令：logs ────────────────
cmd_logs() {
    local svc=${1:-console}
    case "$svc" in
        console|vite|frontend)
            if [ -f "$CONSOLE_LOG_FILE" ]; then
                tail -f "$CONSOLE_LOG_FILE"
            else
                err "前端日志不存在: $CONSOLE_LOG_FILE"
                exit 1
            fi
            ;;
        *)
            $COMPOSE logs -f "$svc"
            ;;
    esac
}

# ──────────────── 入口 ────────────────
case "${1:-}" in
    up)   cmd_up ;;
    down) cmd_down ;;
    logs) shift; cmd_logs "$@" ;;
    *)
        echo "用法: bash scripts/dev.sh {up|down|logs [svc]}"
        echo "  up          启动全栈（Docker 后端 + 本地前端 + 自动初始化）"
        echo "  down        停止全栈"
        echo "  logs [svc]  查看日志（默认前端；svc 如 sm/am/worker 看后端）"
        exit 1
        ;;
esac
