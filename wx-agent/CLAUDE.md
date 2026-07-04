# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Repository Purpose

This is a **documentation-only repository** for the WxAgent project. It contains no source code, build system, or tests. All content is in Chinese (Markdown). When editing these docs, preserve the Chinese language and the existing document structure.

## Files

- `WxAgent项目介绍.md` — The canonical architecture document (~87KB). Covers the Agent Loop, three-layer decoupled architecture, Tool Server lifecycle, Skill/MCP comparison, and all 7 loop steps with source-path references.
- `整体描述.md` — A condensed analysis report comparing WxAgent against OpenCode/OpenClaw, summarizing core innovations and use cases.
- `测试环境redis.yaml` — Test-environment Redis connection config (host, port, password). Treat as a secret; do not commit changes that expose credentials.

## WxAgent Architecture (what the docs describe)

WxAgent is an enterprise, multi-tenant, cloud-native AI Agent platform. The actual implementation lives across multiple separate microservice repos (not in this repo): `wx-agent-account-manager`, `wx-agent-session-manager`, `wx-agent-core-tool-server`, `wx-agent-misc-tool-server`, `wx-agent-qiwei-backend`, `wx-agent-worker`, `skill-manager`, and the `een` framework SDK.

### Three-layer decoupled architecture

1. **Control Plane** (any frontend): 企微 sidebar / Web / mobile / CLI → calls `POST /api/v1/sessions/{key}/send` or `/notify`.
2. **Agent Environment** (pure cloud): `account-manager` + `session-manager` + Tool Servers, backed by MySQL (persistence) + Redis (coordination).
3. **Execution Environment** (Worker, anywhere): k8s container / local laptop / remote server. Exposes `/fs/*` and `/process/*` HTTP APIs.

### Agent Loop — HTTP callback-driven (not a `while` loop)

The loop "turns around" at the network boundary, not in a function call stack. Key flow: `launch_llm_round()` → LLM SSE → `dispatch_tool()` (fire-and-forget) → session status `"waiting"` → Tool Server runs → `POST /tool-result` → Redis atomic `DECR` on `round:{session}:{run_id}` → when counter hits 0, `launch_llm_round()` fires again.

State machine: `idle → running → waiting → running → idle`. No `while(true)`; the "回去" is the next HTTP request.

### Key mechanisms to keep consistent when editing docs

- **Distributed lock**: `Redis SETNX session:lock:{key}` (TTL 300s) — only one pod handles a session at a time.
- **Pending messages**: `MySQL pending_messages` table queues `send` / `notify` / `compact` sources; `drain_all_pending()` consumes atomically.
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
- Source-path references in the docs (e.g. `runner.py:173-246`, `chat.py:70-91`) point to the implementation repos, not this one. Preserve them verbatim.
- The ASCII diagrams use box-drawing characters and plain `│ ├ └ ▼` markers; match the existing style when adding diagrams.
