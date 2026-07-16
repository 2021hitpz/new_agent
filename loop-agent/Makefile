# LoopAgent 开发快捷命令
# 使用：make <target>

PYTHON ?= python
AM_PORT ?= 28080
SM_PORT ?= 28081
WORKER_PORT ?= 28082
CTS_PORT ?= 38083
MTS_PORT ?= 38084
INT_PORT ?= 38085
SKM_PORT ?= 38086

AM_URL ?= http://127.0.0.1:$(AM_PORT)
SM_URL ?= http://127.0.0.1:$(SM_PORT)

CONSOLE_DIR ?= loop-agent-console

.PHONY: help venv install dev dev-bg up down logs register test lint clean dev-up dev-down dev-logs console-install console-dev console-build local-up local-down local-logs

help:  ## 显示帮助
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}'

venv:  ## 创建 Python venv
	python3 -m venv .venv
	.venv/bin/pip install --upgrade pip
	.venv/bin/pip install fastapi 'uvicorn[standard]' httpx 'sqlalchemy[asyncio]' aiosqlite 'redis[hiredis]' pydantic pydantic-settings pyyaml python-multipart

install: venv  ## 安装依赖（同 venv）

dev:  ## 本地启动所有服务（前台，6 个终端窗口）
	@echo "建议用 tmux/zellij 分屏，分别在以下目录启动："
	@echo "  cd loop-agent-worker && PYTHONPATH=../een:. ../.venv/bin/python -m uvicorn app.main:app --port $(WORKER_PORT)"
	@echo "  cd loop-agent-account-manager && PYTHONPATH=../een:. ../.venv/bin/python -m uvicorn app.main:app --port $(AM_PORT)"
	@echo "  cd loop-agent-session-manager && PYTHONPATH=../een:. ../.venv/bin/python -m uvicorn app.main:app --port $(SM_PORT)"
	@echo "  cd loop-agent-core-tool-server && PYTHONPATH=../een:. ../.venv/bin/python -m uvicorn app.main:app --port $(CTS_PORT)"
	@echo "  cd loop-agent-misc-tool-server && PYTHONPATH=../een:. ../.venv/bin/python -m uvicorn app.main:app --port $(MTS_PORT)"
	@echo "  cd loop-agent-integration-backend && PYTHONPATH=../een:. ../.venv/bin/python -m uvicorn app.main:app --port $(INT_PORT)"
	@echo "  cd loop-agent-skill-manager && PYTHONPATH=../een:. ../.venv/bin/python -m uvicorn app.main:app --port $(SKM_PORT)"

dev-worker:  ## 仅启动 Worker
	cd loop-agent-worker && PYTHONPATH=../een:. ../.venv/bin/python -m uvicorn app.main:app --port $(WORKER_PORT) --reload

dev-am:  ## 仅启动 Account Manager
	cd loop-agent-account-manager && PYTHONPATH=../een:. ../.venv/bin/python -m uvicorn app.main:app --port $(AM_PORT) --reload

dev-sm:  ## 仅启动 Session Manager
	cd loop-agent-session-manager && PYTHONPATH=../een:. ../.venv/bin/python -m uvicorn app.main:app --port $(SM_PORT) --reload

dev-cts:  ## 仅启动 Core Tool Server
	cd loop-agent-core-tool-server && PYTHONPATH=../een:. ../.venv/bin/python -m uvicorn app.main:app --port $(CTS_PORT) --reload

dev-mts:  ## 仅启动 Misc Tool Server
	cd loop-agent-misc-tool-server && PYTHONPATH=../een:. ../.venv/bin/python -m uvicorn app.main:app --port $(MTS_PORT) --reload

dev-integration:  ## 仅启动 Integration Backend
	cd loop-agent-integration-backend && PYTHONPATH=../een:. ../.venv/bin/python -m uvicorn app.main:app --port $(INT_PORT) --reload

dev-skm:  ## 仅启动 Skill Manager
	cd loop-agent-skill-manager && PYTHONPATH=../een:. ../.venv/bin/python -m uvicorn app.main:app --port $(SKM_PORT) --reload

up:  ## Podman/Docker Compose 启动全栈
	@if command -v podman >/dev/null 2>&1; then \
		podman compose up -d; \
	else \
		docker compose up -d; \
	fi
	@echo ""
	@echo "等待 10s 让服务就绪..."
	@sleep 10
	@$(MAKE) register

down:  ## 停止全栈
	@if command -v podman >/dev/null 2>&1; then \
		podman compose down; \
	else \
		docker compose down; \
	fi

logs:  ## 查看所有服务日志
	@if command -v podman >/dev/null 2>&1; then \
		podman compose logs -f; \
	else \
		docker compose logs -f; \
	fi

register:  ## 注册工具服务器 + Worker + 同步配置（启动后执行）
	@echo "==> 注册 core-tool-server..."
	@curl -sS -X POST $(AM_URL)/api/v1/tool-servers/register \
		-H 'Content-Type: application/json' \
		-d '{"url":"http://core-tool-server:$(CTS_PORT)","name":"core"}' || true
	@echo ""
	@echo "==> 注册 misc-tool-server..."
	@curl -sS -X POST $(AM_URL)/api/v1/tool-servers/register \
		-H 'Content-Type: application/json' \
		-d '{"url":"http://misc-tool-server:$(MTS_PORT)","name":"misc"}' || true
	@echo ""
	@echo "==> 注册 integration-backend..."
	@curl -sS -X POST $(AM_URL)/api/v1/tool-servers/register \
		-H 'Content-Type: application/json' \
		-d '{"url":"http://integration-backend:$(INT_PORT)","name":"integration"}' || true
	@echo ""
	@echo "==> 注册 skill-manager..."
	@curl -sS -X POST $(AM_URL)/api/v1/tool-servers/register \
		-H 'Content-Type: application/json' \
		-d '{"url":"http://skill-manager:$(SKM_PORT)","name":"skill-manager"}' || true
	@echo ""
	@echo "==> 注册 Worker..."
	@curl -sS -X POST $(AM_URL)/api/v1/worker/register \
		-H 'Content-Type: application/json' \
		-d '{"name":"local","worker_url":"http://worker:$(WORKER_PORT)","type":"local"}' || true
	@echo ""
	@echo "==> 同步默认配置..."
	@curl -sS -X POST $(AM_URL)/api/v1/config/sync || true
	@echo ""
	@echo "==> 注册完成"

register-local:  ## 本地启动模式下注册（用 127.0.0.1）
	@echo "==> 注册 core-tool-server (本地)..."
	@curl -sS -X POST $(AM_URL)/api/v1/tool-servers/register \
		-H 'Content-Type: application/json' \
		-d '{"url":"http://127.0.0.1:$(CTS_PORT)","name":"core"}' || true
	@echo ""
	@echo "==> 注册 misc-tool-server (本地)..."
	@curl -sS -X POST $(AM_URL)/api/v1/tool-servers/register \
		-H 'Content-Type: application/json' \
		-d '{"url":"http://127.0.0.1:$(MTS_PORT)","name":"misc"}' || true
	@echo ""
	@echo "==> 注册 integration-backend (本地)..."
	@curl -sS -X POST $(AM_URL)/api/v1/tool-servers/register \
		-H 'Content-Type: application/json' \
		-d '{"url":"http://127.0.0.1:$(INT_PORT)","name":"integration"}' || true
	@echo ""
	@echo "==> 注册 skill-manager (本地)..."
	@curl -sS -X POST $(AM_URL)/api/v1/tool-servers/register \
		-H 'Content-Type: application/json' \
		-d '{"url":"http://127.0.0.1:$(SKM_PORT)","name":"skill-manager"}' || true
	@echo ""
	@echo "==> 注册 Worker (本地)..."
	@curl -sS -X POST $(AM_URL)/api/v1/worker/register \
		-H 'Content-Type: application/json' \
		-d '{"name":"local","worker_url":"http://127.0.0.1:$(WORKER_PORT)","type":"local"}' || true
	@echo ""
	@echo "==> 同步默认配置..."
	@curl -sS -X POST $(AM_URL)/api/v1/config/sync || true
	@echo ""

demo-account:  ## 创建测试账号 + session
	@echo "==> 创建账号..."
	@curl -sS -X POST $(AM_URL)/api/v1/accounts \
		-H 'Content-Type: application/json' \
		-d '{"name":"test-account","default_worker_url":"http://127.0.0.1:$(WORKER_PORT)"}'
	@echo ""
	@echo "==> 创建 session..."
	@curl -sS -X POST $(AM_URL)/api/v1/sessions \
		-H 'Content-Type: application/json' \
		-d '{"account_id":1}'
	@echo ""

send:  ## 发送测试消息（用法：make send MSG="你好"）
	@if [ -z "$(MSG)" ]; then echo "用法: make send MSG='你好' SESSION=key"; exit 1; fi
	@if [ -z "$(SESSION)" ]; then echo "用法: make send MSG='你好' SESSION=key"; exit 1; fi
	@curl -sS -X POST $(SM_URL)/api/v1/sessions/$(SESSION)/send \
		-H 'Content-Type: application/json' \
		-d '{"content":"$(MSG)"}'

events:  ## 订阅 session 事件 SSE（用法：make events SESSION=key）
	@if [ -z "$(SESSION)" ]; then echo "用法: make events SESSION=key"; exit 1; fi
	@curl -N $(AM_URL)/api/v1/sessions/$(SESSION)/events

test:  ## 运行单元测试 + lint
	@echo "==> 运行 een SDK 单元测试（55 个）..."
	@PYTHONPATH=een:. .venv/bin/python -m pytest een/tests/ -v
	@echo "==> ruff lint 检查..."
	@.venv/bin/ruff check een/ loop-agent-*/
	@echo "==> 验证所有服务可加载..."
	@for svc in loop-agent-worker loop-agent-account-manager loop-agent-session-manager \
	            loop-agent-core-tool-server loop-agent-misc-tool-server \
	            loop-agent-integration-backend loop-agent-skill-manager; do \
		echo "  - $$svc"; \
		PYTHONPATH=een:. .venv/bin/python -c "import sys; sys.path.insert(0,'$$svc'); sys.path.insert(0,'een'); import app.main" \
			|| { echo "    [失败] $$svc 加载失败"; exit 1; }; \
	done
	@echo "所有测试通过 + 所有服务可加载。"

lint:  ## 运行 ruff 代码检查
	@.venv/bin/ruff check een/ loop-agent-*/

clean:  ## 清理（删除 DB + workspace）
	rm -f loop_agent.db loop_agent.db-*
	@if command -v podman >/dev/null 2>&1; then \
		podman compose down -v 2>/dev/null || true; \
	else \
		docker compose down -v 2>/dev/null || true; \
	fi

# ==================== 一键全栈 ====================

dev-up:  ## 一键启动全栈（Docker 后端 + 本地前端 + 自动初始化）
	bash scripts/dev.sh up

dev-down:  ## 停止全栈（vite + 后端容器）
	bash scripts/dev.sh down

dev-logs:  ## 查看日志（make dev-logs svc=sm 看指定服务，默认前端）
	bash scripts/dev.sh logs $(svc)

# ==================== 本地全栈（不用 Docker） ====================
# 7 个服务全部跑在宿主机，worker 继承本地 PATH，可执行 wx-cli 跑真实 skill。
# 与 Docker 模式端口相同，两者不可同时运行（切换前先 dev-down / local-down）。

local-up:  ## 一键本地启动全栈（7 服务 + register + demo 账号，不依赖 Docker）
	bash scripts/dev-local.sh up

local-down:  ## 停止本地全栈
	bash scripts/dev-local.sh down

local-logs:  ## 查看本地服务日志（make local-logs svc=worker）
	bash scripts/dev-local.sh logs $(svc)

# ==================== 前端控制台 ====================

console-install:  ## 安装前端依赖
	cd $(CONSOLE_DIR) && npm install

console-dev:  ## 启动前端开发服务器（http://localhost:5173）
	cd $(CONSOLE_DIR) && npm run dev

console-build:  ## 构建前端生产包
	cd $(CONSOLE_DIR) && npm run build
