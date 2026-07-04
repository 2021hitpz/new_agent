# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Repository Purpose

This is the **LoopAgent** project — an enterprise, multi-tenant, cloud-native AI Agent platform built on an HTTP callback-driven Agent Loop (not a `while` loop). The repo contains the full implementation: 7 microservices, the `een` shared SDK, a React frontend console, Docker Compose orchestration, and architecture docs.

## Project Structure

```
loop-agent/
├── Makefile                          # 开发快捷命令（make help）
├── docker-compose.yaml               # 全栈编排（8 服务）
├── pyproject.toml                    # workspace 根
├── een/                              # 共享 SDK 框架（LLM、DB、Redis、agents）
│   ├── een/sdk/
│   └── tests/                        # SDK 单元测试（make test）
├── loop-agent-account-manager/       # 账号管理（AM, port 28080）
├── loop-agent-session-manager/       # 会话管理（SM, port 28081）
├── loop-agent-worker/                # Worker（port 28082）
├── loop-agent-core-tool-server/      # 核心工具服务器（CTS, port 38083）
├── loop-agent-misc-tool-server/      # 杂项工具服务器（MTS, port 38084）
├── loop-agent-integration-backend/   # 集成后端（port 38085）
├── loop-agent-skill-manager/         # Skill 管理器（SKM, port 38086）
├── loop-agent-console/               # React 前端控制台（Vite, port 5173）
├── config/                           # 运行时配置（app_config.yaml, redis.yaml, llm_config.yaml）
├── scripts/                          # 开发脚本（dev.sh, dev-local.sh, e2e 测试）
├── skills/                           # SKILL.md 文件目录
├── docs/                             # 架构文档 + OpenAPI
├── LoopAgent项目介绍.md               # 架构圣经（~87KB）
└── 整体描述.md                        # 对比分析报告
```

## Quick Start

```bash
# Docker 模式
make dev-up          # 启动全栈（后端容器 + 前端 + 自动注册）

# 本地模式（不用 Docker，7 服务跑宿主机）
make local-up        # 启动 + register + demo 账号

# 前端开发
make console-dev     # http://localhost:5173

# 测试
make test            # een SDK 单元测试 + 7 服务 import 验证

# 管理命令
make register        # 注册工具服务器 + Worker
make demo-account    # 创建测试账号 + session
make send MSG="你好" SESSION=<key>   # 发送消息
make events SESSION=<key>            # 订阅 SSE
make clean           # 清理 DB + 容器
```

## LoopAgent Architecture

LoopAgent is an enterprise, multi-tenant, cloud-native AI Agent platform. The implementation lives in this repo across 7 microservices + the `een` framework SDK.

### Three-layer decoupled architecture

1. **Control Plane** (any frontend): IM sidebar / Web / mobile / CLI → calls `POST /api/v1/sessions/{key}/send` or `/notify`.
2. **Agent Environment** (pure cloud): `account-manager` + `session-manager` + Tool Servers, backed by SQLite (default) / MySQL (production) for persistence + Redis for coordination.
3. **Execution Environment** (Worker, anywhere): k8s container / local laptop / remote server. Exposes `/fs/*` and `/process/*` HTTP APIs.

### Agent Loop — HTTP callback-driven (not a `while` loop)

The loop "turns around" at the network boundary, not in a function call stack. Key flow: `launch_llm_round()` → LLM SSE → `dispatch_tool()` (fire-and-forget) → session status `"waiting"` → Tool Server runs → `POST /tool-result` → Redis atomic `DECR` on `round:{session}:{run_id}` → when counter hits 0, `launch_llm_round()` fires again.

State machine: `idle → running → waiting → running → idle`. No `while(true)`; the "回去" is the next HTTP request.

### Key mechanisms

- **Distributed lock**: `Redis SETNX session:lock:{key}` (TTL 300s) — only one pod handles a session at a time.
- **Pending messages**: `pending_messages` table queues `send` / `notify` / `compact` sources; `drain_all_pending()` consumes atomically.
- **Compaction-aware history**: `load_history()` uses `cutoff_seq` to skip messages before the last compaction point.
- **Tool registration is dynamic & cross-service**: Tool Servers self-register via `POST /api/v1/tool-servers/register`; AM pulls `/tools/manifest` and UPSERTs into `tool_registry`. No restarts needed.
- **Background Task + Notify**: `spawn_background_task()` for long-running tools (e.g. `process.start`); result delivered later via `POST /sessions/{key}/notify`, enqueued as `source="notify"`.
- **Tool Group expand/collapse**: `session_tool_expansions` table; expanded groups auto-fold after 5 rounds (`expand_rounds_remaining` decremented per `tick_expansions()`).
- **Three-level env var isolation**: `account_env_vars` → `session_env_vars` (cascade on session create) → resolved at tool-execution time via `resolve_env(session_key)`.
- **Timeout recovery**: background poller every 30s finds sessions stuck in `"waiting"` for >120s and resumes them.

### Extension strategy

- **Tool Server is the native extension**: `@tool` decorator + `create_tool_router()` from the `een` SDK. Each tool is 10-50 lines; auto-registers `/tools/manifest` and `/tools/invoke`.
- **Skill is a compatibility layer**: `skill-manager` exposes SKILL.md content as a Tool — not native.
- **MCP is not supported**: stdio transport conflicts with cloud deployment; stateful long-connections conflict with stateless horizontal scaling.

## Editing Conventions

- All prose is Chinese — keep it that way. Code identifiers (variable/function names) stay in their original language.
- Source-path references in `LoopAgent项目介绍.md` (e.g. `runner.py:173-246`, `chat.py:70-91`) point to files in this repo. Preserve them verbatim.
- The ASCII diagrams use box-drawing characters and plain `│ ├ └ ▼` markers; match the existing style when adding diagrams.
- Redis password `wx_agent_test` is intentionally preserved across docker-compose.yaml, config/redis.yaml, and dev-local.sh — do not rename it.
