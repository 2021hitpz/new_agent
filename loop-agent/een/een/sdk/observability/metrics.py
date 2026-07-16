"""Prometheus 指标 + Hook 采集。

通过 hook 框架自动采集 Agent Loop 指标，无需回头改 runner.py。

指标：
- loop_agent_rounds_total: 轮次总数（labels: session_key, status）
- loop_agent_rounds_failed: 失败轮次数（labels: session_key）
- loop_agent_tool_calls_total: 工具调用总数（labels: tool_name）
- loop_agent_llm_tokens_total: LLM token 用量（labels: session_key, type）
- loop_agent_round_duration_seconds: 轮次耗时直方图（labels: session_key）
"""
from __future__ import annotations

import logging
import time

from prometheus_client import Counter, Histogram, generate_latest

from ..harness import (
    LLMStreamEvent,
    RoundEndContext,
    RoundStartContext,
    ToolDispatchContext,
    register_hook,
)

logger = logging.getLogger(__name__)

# ──────────────── Prometheus 指标定义 ────────────────

_rounds_total = Counter(
    "loop_agent_rounds_total",
    "LLM 轮次总数",
    ["session_key", "status"],
)

_rounds_failed = Counter(
    "loop_agent_rounds_failed",
    "失败轮次数",
    ["session_key"],
)

_tool_calls_total = Counter(
    "loop_agent_tool_calls_total",
    "工具调用总数",
    ["tool_name"],
)

_llm_tokens_total = Counter(
    "loop_agent_llm_tokens_total",
    "LLM token 用量",
    ["session_key", "type"],
)

_round_duration = Histogram(
    "loop_agent_round_duration_seconds",
    "轮次耗时（秒）",
    ["session_key"],
)

# 用于 readyz 检查的 registry 引用
METRICS_REGISTRY = None  # prometheus_client 使用全局 REGISTRY

# round_start 时间记录
_round_start_times: dict[str, float] = {}


def install_metrics_hooks() -> None:
    """注册指标采集 hook。在 SM lifespan 中调用。

    如果 hook 已注册则跳过（避免重复注册）。
    """
    from ..harness.registry import list_hooks

    existing_start = list_hooks("round_start")
    if _on_round_start not in existing_start:
        register_hook("round_start", _on_round_start)
        register_hook("llm_stream", _on_llm_stream)
        register_hook("tool_dispatch", _on_tool_dispatch)
        register_hook("round_end", _on_round_end)
        logger.info("metrics hooks 已安装")


async def _on_round_start(ctx: RoundStartContext) -> None:
    """round_start：记录开始时间 + 递增 rounds_total(status=started)。"""
    _round_start_times[ctx.run_id] = time.time()
    _rounds_total.labels(session_key=ctx.session_key, status="started").inc()


async def _on_llm_stream(ctx: LLMStreamEvent) -> None:
    """llm_stream：done 事件时采集 token 用量。"""
    ev = ctx.event
    if ev.type == "done" and ev.usage:
        usage = ev.usage
        prompt_tokens = usage.get("prompt_tokens", 0)
        completion_tokens = usage.get("completion_tokens", 0)
        if prompt_tokens:
            _llm_tokens_total.labels(
                session_key=ctx.session_key, type="prompt"
            ).inc(prompt_tokens)
        if completion_tokens:
            _llm_tokens_total.labels(
                session_key=ctx.session_key, type="completion"
            ).inc(completion_tokens)


async def _on_tool_dispatch(ctx: ToolDispatchContext) -> None:
    """tool_dispatch：递增 tool_calls_total。"""
    _tool_calls_total.labels(tool_name=ctx.tool_name).inc()


async def _on_round_end(ctx: RoundEndContext) -> None:
    """round_end：递增 rounds_total(status=done/failed) + 观察耗时。"""
    status = "failed" if ctx.error else "done"
    _rounds_total.labels(session_key=ctx.session_key, status=status).inc()
    if ctx.error:
        _rounds_failed.labels(session_key=ctx.session_key).inc()

    # 耗时直方图
    start = _round_start_times.pop(ctx.run_id, None)
    if start is not None:
        duration = time.time() - start
        _round_duration.labels(session_key=ctx.session_key).observe(duration)
    elif ctx.duration_ms > 0:
        _round_duration.labels(session_key=ctx.session_key).observe(
            ctx.duration_ms / 1000.0
        )


def generate_metrics() -> bytes:
    """返回 Prometheus exposition 格式的指标数据。"""
    return generate_latest()
