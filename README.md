# LoopAgent

一个基于 HTTP 回调驱动的 Agent Loop 框架 —— 非传统 `while` 循环，而是在网络边界 turn around 的多租户、云原生 AI Agent 平台。

## 核心特性

**Agent Loop**：HTTP 回调驱动，状态机 `idle → running → waiting → running → idle`，轮次回环靠 Redis 原子 DECR 触发，无需 `while(true)`。

**Harness 工程**（可观测 / 可评估 / 可回放 / 可扩展 / 可回归 / 可运维）：
- **Hook 框架**：5 埋点（round_start / llm_request / llm_stream / tool_dispatch / round_end），所有横切关注点通过 hook 实现，不侵入 `runner.py`
- **Trace 持久化**：每轮 LLM 交互自动录制到 DB（request / response / tool_calls / usage / duration / error）
- **Eval / Replay**：ReplayProvider 从 trace 回放 LLM 响应，EvalCase 断言工具调用和文本内容
- **可观测性**：structlog JSON 日志 + Prometheus 指标（rounds / tool_calls / tokens / duration）+ `/readyz` + `/metrics`
- **韧性**：熔断器（5 次失败打开 / 30s 半开）+ tenacity 重试 + 死信队列
- **安全**：API Key 鉴权中间件 + 审计日志 hook

**7 微服务 + een SDK**：
- Account Manager (28080) — 账号 / 会话 / 工具注册 / SSE
- Session Manager (28081) — 聊天 / LLM 轮次 / Trace / Eval
- Worker (28082) — 文件系统 / 进程管理
- Core Tool Server (38083) — memory / process / plan 工具组
- Misc Tool Server (38084) — 杂项工具
- Integration Backend (38085) — 集成工具
- Skill Manager (38086) — SKILL.md → Tool 兼容层

## 快速开始

```bash
cd loop-agent
make dev-up        # Docker 全栈启动
# 或
make local-up      # 本地全栈启动（不用 Docker）
make test          # 运行测试 + lint（55 个测试）
make lint          # 仅 ruff 代码检查
```

## 验证 harness 能力

```bash
# Trace 查询
curl http://127.0.0.1:28081/api/v1/sessions/<key>/traces

# Prometheus 指标
curl http://127.0.0.1:28081/metrics

# 就绪检查
curl http://127.0.0.1:28081/readyz

# 运行 eval
curl -X POST http://127.0.0.1:28081/api/v1/eval/run \
  -H 'Content-Type: application/json' \
  -d '{"session_key":"<key>","expected_tool_calls":[],"max_rounds":5}'
```

## 文档

- `loop-agent/CLAUDE.md` — Claude Code 项目指南
- `loop-agent/LoopAgent项目介绍.md` — 架构圣经（~87KB，含 harness 工程 8 Phase 详解）
- `loop-agent/整体描述.md` — 对比分析报告 + 成熟度评估
- `loop-agent/docs/api/openapi.yaml` — OpenAPI 契约规范
- `loop-agent/docs/architecture/` — SSE 协议 / 前端架构 / 组件设计
