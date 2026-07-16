"""审计日志 hook。

通过 harness hook 框架自动记录审计级别的日志：
- round_start: 记录会话和 run_id
- tool_dispatch: 记录工具调用
- round_end: 记录轮次结束（含耗时、错误）

所有日志通过 logger name="audit" 输出，便于在日志收集中过滤审计事件。
"""
from __future__ import annotations

import logging

from ..harness.registry import list_hooks, register_hook
from ..harness.types import (
    RoundEndContext,
    RoundStartContext,
    ToolDispatchContext,
)

audit_logger = logging.getLogger("audit")


def install_audit_hooks() -> None:
    """注册审计 hook。在 SM lifespan 中调用。

    如果 hook 已注册则跳过（避免重复注册）。
    """
    existing_start = list_hooks("round_start")
    if _audit_round_start not in existing_start:
        register_hook("round_start", _audit_round_start)
        register_hook("tool_dispatch", _audit_tool_dispatch)
        register_hook("round_end", _audit_round_end)
        logging.getLogger("audit").info("audit hooks 已安装")


async def _audit_round_start(ctx: RoundStartContext) -> None:
    """round_start：记录审计日志。"""
    audit_logger.info(
        "round_start session=%s run_id=%s started_at=%d",
        ctx.session_key,
        ctx.run_id,
        ctx.started_at,
    )


async def _audit_tool_dispatch(ctx: ToolDispatchContext) -> None:
    """tool_dispatch：记录工具调用审计日志。"""
    audit_logger.info(
        "tool_dispatch session=%s run_id=%s tool=%s call_id=%s",
        ctx.session_key,
        ctx.run_id,
        ctx.tool_name,
        ctx.call_id,
    )


async def _audit_round_end(ctx: RoundEndContext) -> None:
    """round_end：记录轮次结束审计日志。"""
    tool_count = len(ctx.tool_calls)
    status = "failed" if ctx.error else "done"
    audit_logger.info(
        "round_end session=%s run_id=%s status=%s tools=%d duration_ms=%d error=%s",
        ctx.session_key,
        ctx.run_id,
        status,
        tool_count,
        ctx.duration_ms,
        ctx.error or "",
    )
