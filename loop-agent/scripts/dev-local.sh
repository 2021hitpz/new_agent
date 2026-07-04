#!/bin/bash
# 一键本地启动全栈（7 个服务全部跑在宿主机，不依赖 Docker）
#
# 目的：让 worker 跑在本地，其 /process/exec 继承宿主 PATH，agent 即可执行
#       wx-cli，从而能跑 ~/.workbuddy/skills/ 下的真实 skill。
#
# 用法：
#   bash scripts/dev-local.sh up         启动全栈（7 服务 + register + demo 账号 + wx-cli 验证）
#   bash scripts/dev-local.sh down       停止全栈
#   bash scripts/dev-local.sh logs [svc] 查看日志（svc ∈ am/sm/worker/cts/mts/integration/skm）
set -e

# ──────────────── 定位项目根目录 ────────────────
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$PROJECT_ROOT"

# ──────────────── 常量 ────────────────
AM_URL=http://127.0.0.1:28080
SM_URL=http://127.0.0.1:28081
WORKER_URL=http://127.0.0.1:28082
LOG_DIR=logs
DEMO_ACCOUNT_NAME="demo-account"
# 关键：本地模式 SM 直连 worker，必须用 127.0.0.1（Docker 模式才用 http://worker:28082）
DEMO_WORKER_URL="http://127.0.0.1:28082"
# 真实 skill（作文批改、试卷批改等）存放在这里；项目 skills/ 仅含 debugging
SKILLS_DIR="$HOME/.workbuddy/skills"
# 本地占用端口（与 Docker 模式一致，两者不可同时运行）
ALL_PORTS=(28080 28081 28082 38083 38084 38085 38086)

mkdir -p "$LOG_DIR"

# ──────────────── 工具函数 ────────────────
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

# ──────────────── Redis 密码自动检测 ────────────────
# 实测当前环境 Redis 配置了密码 wx_agent_test（与 config/redis.yaml 一致），
# 但其它机器可能是 brew 默认无密码。先试无密码，不通则试 wx_agent_test。
detect_redis_url() {
    if redis-cli -h 127.0.0.1 -p 6379 ping 2>/dev/null | grep -q PONG; then
        echo "redis://127.0.0.1:6379/0"
        return 0
    fi
    if redis-cli -h 127.0.0.1 -p 6379 -a wx_agent_test ping 2>/dev/null | grep -q PONG; then
        echo "redis://:wx_agent_test@127.0.0.1:6379/0"
        return 0
    fi
    return 1
}

# ──────────────── wx-cli 检测 ────────────────
# worker 的 process.py 用 os.environ.copy() 继承启动环境，把 wx-cli 所在
# 目录注入 PATH 后，worker 子进程即可找到 wx-cli。token 配置靠 HOME 继承。
detect_wx_cli_dir() {
    local dir
    dir="$(command -v wx-cli 2>/dev/null | xargs dirname 2>/dev/null)" || dir=""
    if [ -z "$dir" ]; then
        # 尝试加载交互式 shell 的 PATH（如 gvm/go bin）
        dir="$(source ~/.zshrc 2>/dev/null; command -v wx-cli 2>/dev/null | xargs dirname 2>/dev/null)" || dir=""
    fi
    echo "$dir"
}

# ──────────────── 启动单个服务 ────────────────
# 用法: start_svc <name> <dir> <port> [KEY=VALUE ...]
# 全局 export 的 REDIS_URL/DATABASE_URL/PYTHONPATH/LLM_CONFIG_FILE/
# SESSION_MANAGER_URL/PATH 所有子进程继承；额外 env（SELF_URL/SKILLS_DIR）
# 通过 env 命令注入。
start_svc() {
    local name=$1 dir=$2 port=$3
    shift 3
    local pid_file="$LOG_DIR/$name.pid"
    if is_running "$pid_file"; then
        warn "$name 已在运行 (pid=$(cat "$pid_file"))，跳过启动"
        return 0
    fi
    info "启动 $name (port $port)..."
    (
        cd "$PROJECT_ROOT/$dir"
        env "$@" \
            "$PROJECT_ROOT/.venv/bin/python" -m uvicorn app.main:app \
            --host 0.0.0.0 --port "$port"
    ) > "$LOG_DIR/$name.log" 2>&1 &
    echo $! > "$pid_file"
}

# ──────────────── demo 账号 / session（幂等） ────────────────
# 复用 dev.sh 模式，但本地模式复用已有 demo-account 时，若 worker_url 不是
# 127.0.0.1（可能是 Docker 模式留下的 http://worker:28082），通过 PATCH 修正。
ensure_demo_account() {
    local existing_id resp new_id current_worker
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
        # 修正 worker_url（Docker→本地 切换时必要）
        current_worker=$(curl -fsS "$AM_URL/api/v1/accounts/$existing_id" 2>/dev/null \
            | python3 -c "import sys,json;print(json.load(sys.stdin).get('default_worker_url',''))" 2>/dev/null || true)
        if [ -n "$current_worker" ] && [ "$current_worker" != "$DEMO_WORKER_URL" ]; then
            curl -sS -X PATCH "$AM_URL/api/v1/accounts/$existing_id/config" \
                -H 'Content-Type: application/json' \
                -d "{\"default_worker_url\":\"$DEMO_WORKER_URL\"}" >/dev/null 2>&1 || true
            ok "已修正 demo 账号 worker_url: $current_worker → $DEMO_WORKER_URL"
        fi
        ok "复用已有 demo 账号 (id=$existing_id)"
        echo "$existing_id"
        return 0
    fi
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

# ──────────────── wx-cli 可达性验证（核心目标） ────────────────
verify_wx_cli() {
    info "验证 wx-cli 可达性（经 worker /process/exec）..."
    local resp out
    resp=$(curl -sS --max-time 20 -X POST "$WORKER_URL/process/exec" \
        -H 'Content-Type: application/json' \
        -d '{"command":"wx-cli version"}' 2>&1 || true)
    if echo "$resp" | grep -q '"exit_code":0'; then
        out=$(echo "$resp" | python3 -c "import sys,json;print(json.load(sys.stdin).get('stdout','').strip())" 2>/dev/null || echo "OK")
        ok "wx-cli 可达: $out"
    else
        warn "wx-cli 验证未通过（worker 可能仍在初始化，或 wx-cli 不在 PATH）"
        warn "返回: $resp"
        warn "可手动重试: curl -X POST $WORKER_URL/process/exec -H 'Content-Type: application/json' -d '{\"command\":\"wx-cli version\"}'"
    fi
}

# ──────────────── 端口冲突检测 ────────────────
check_ports() {
    local busy=() p
    for p in "${ALL_PORTS[@]}"; do
        if lsof -ti:"$p" >/dev/null 2>&1; then busy+=("$p"); fi
    done
    if [ ${#busy[@]} -gt 0 ]; then
        err "端口被占用: ${busy[*]}"
        err "请先执行: make local-down  或  make dev-down"
        return 1
    fi
}

# ──────────────── 子命令：up ────────────────
cmd_up() {
    # —— 前置检查：Redis ——
    info "检测 Redis..."
    if ! command -v redis-cli >/dev/null 2>&1; then
        err "未找到 redis-cli，请先安装: brew install redis"
        exit 1
    fi
    REDIS_URL=$(detect_redis_url) || {
        err "Redis 不可达（127.0.0.1:6379），请先启动: brew services start redis"
        exit 1
    }
    ok "Redis 可达 ($REDIS_URL)"

    # —— 前置检查：venv ——
    if [ ! -x "$PROJECT_ROOT/.venv/bin/python" ]; then
        err "未找到 .venv，请先执行: make venv"
        exit 1
    fi
    ok "venv 就绪"

    # —— 前置检查：wx-cli ——
    local wx_cli_dir
    wx_cli_dir=$(detect_wx_cli_dir)
    if [ -n "$wx_cli_dir" ]; then
        ok "wx-cli 就绪 ($wx_cli_dir/wx-cli)"
    else
        warn "未找到 wx-cli，worker 将无法执行 skill（不阻塞启动）"
    fi

    # —— 端口冲突检测 ——
    check_ports || exit 1

    # —— 统一环境变量（所有子进程继承）——
    export REDIS_URL
    export DATABASE_URL="sqlite+aiosqlite:///$PROJECT_ROOT/loop_agent.db"  # 绝对路径！
    export PYTHONPATH="$PROJECT_ROOT/een:$PROJECT_ROOT"
    export LLM_CONFIG_FILE="$PROJECT_ROOT/config/llm_config.yaml"
    export APP_CONFIG="$PROJECT_ROOT/config/app_config.yaml"  # config/sync 读取的默认工具+系统提示
    export SESSION_MANAGER_URL=http://127.0.0.1:28081
    # wx-cli PATH 注入（关键）：worker 子进程 os.environ.copy() 继承
    if [ -n "$wx_cli_dir" ]; then
        export PATH="$wx_cli_dir:$PATH"
    fi

    # —— 启动 7 服务（按依赖顺序）——
    info "启动 7 个本地服务..."
    start_svc worker loop-agent-worker 28082
    start_svc am loop-agent-account-manager 28080
    start_svc sm loop-agent-session-manager 28081
    start_svc cts loop-agent-core-tool-server 38083 SELF_URL=http://127.0.0.1:38083
    start_svc mts loop-agent-misc-tool-server 38084 SELF_URL=http://127.0.0.1:38084
    start_svc integration  loop-agent-integration-backend 38085 SELF_URL=http://127.0.0.1:38085
    start_svc skm loop-agent-skill-manager 38086 \
        SELF_URL=http://127.0.0.1:38086 SKILLS_DIR="$SKILLS_DIR"

    # —— 就绪检测 ——
    info "等待服务就绪（每服务最多 60s）..."
    wait_for_url "$WORKER_URL/docs" "Worker" 60 || { tail -20 "$LOG_DIR/worker.log" >&2; exit 1; }
    wait_for_url "$AM_URL/health" "Account Manager" 60 || { tail -20 "$LOG_DIR/am.log" >&2; exit 1; }
    wait_for_url "$SM_URL/health" "Session Manager" 60 || { tail -20 "$LOG_DIR/sm.log" >&2; exit 1; }
    wait_for_url "http://127.0.0.1:38083/health" "Core Tool Server" 60 || { tail -20 "$LOG_DIR/cts.log" >&2; exit 1; }
    wait_for_url "http://127.0.0.1:38084/health" "Misc Tool Server" 60 || { tail -20 "$LOG_DIR/mts.log" >&2; exit 1; }
    wait_for_url "http://127.0.0.1:38085/health" "Integration Backend" 60 || { tail -20 "$LOG_DIR/integration.log" >&2; exit 1; }
    wait_for_url "http://127.0.0.1:38086/health" "Skill Manager" 60 || { tail -20 "$LOG_DIR/skm.log" >&2; exit 1; }

    # —— 注册工具服务器 + Worker + 同步配置（全 127.0.0.1）——
    info "注册工具服务器 + Worker（register-local）..."
    make register-local

    # —— 初始化 demo 账号 + session ——
    info "初始化 demo 账号 + session..."
    local account_id session_key
    account_id=$(ensure_demo_account) || exit 1
    session_key=$(ensure_demo_session "$account_id") || exit 1

    # —— wx-cli 可达性验证 ——
    verify_wx_cli || true

    echo ""
    echo "═══════════════════════════════════════════════════════"
    ok "本地全栈已启动（无 Docker）"
    echo ""
    echo "  Demo Session Key:  $session_key"
    echo "  Demo Account ID:   $account_id"
    echo "  Worker /process:   $WORKER_URL/process/exec"
    echo "  Skills 目录:       $SKILLS_DIR"
    echo ""
    echo "  前端控制台:        make console-dev  →  http://localhost:5173"
    echo "  查看日志:          make local-logs svc=worker"
    echo "  发消息测试:        make send SESSION=$session_key MSG='你好'"
    echo "  停止全栈:          make local-down"
    echo "═══════════════════════════════════════════════════════"
}

# ──────────────── 子命令：down ────────────────
cmd_down() {
    info "停止本地服务..."
    local name pid pid_file
    for name in worker am sm cts mts integration skm; do
        pid_file="$LOG_DIR/$name.pid"
        if is_running "$pid_file"; then
            pid=$(cat "$pid_file")
            kill_tree "$pid"
            sleep 1
            kill -9 "$pid" 2>/dev/null || true
            ok "已停止 $name (pid=$pid)"
        else
            warn "$name 未在运行"
        fi
        rm -f "$pid_file" 2>/dev/null || true
    done
    # 清理端口残留（pid 文件丢失时的兜底）
    local p
    for p in "${ALL_PORTS[@]}"; do
        lsof -ti:"$p" 2>/dev/null | xargs kill -9 2>/dev/null || true
    done
    ok "已停止本地全栈"
}

# ──────────────── 子命令：logs ────────────────
cmd_logs() {
    local svc=${1:-}
    if [ -z "$svc" ]; then
        echo "用法: bash scripts/dev-local.sh logs <svc>"
        echo "  svc ∈ am sm worker cts mts integration skm"
        exit 1
    fi
    local f="$LOG_DIR/$svc.log"
    if [ -f "$f" ]; then
        tail -f "$f"
    else
        err "日志不存在: $f（可用服务: am sm worker cts mts integration skm）"
        exit 1
    fi
}

# ──────────────── 入口 ────────────────
case "${1:-}" in
    up)   cmd_up ;;
    down) cmd_down ;;
    logs) shift; cmd_logs "$@" ;;
    *)
        echo "用法: bash scripts/dev-local.sh {up|down|logs [svc]}"
        echo "  up          一键本地启动全栈（7 服务 + register + demo 账号 + wx-cli 验证）"
        echo "  down        停止全栈"
        echo "  logs [svc]  查看日志（svc ∈ am sm worker cts mts integration skm）"
        exit 1
        ;;
esac
