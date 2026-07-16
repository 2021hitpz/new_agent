"""Trace 录制器：通过 Hook 框架自动录制每轮 LLM 交互的完整 trace。

注册 5 个 hook：
- round_start: 初始化缓冲
- llm_request: 录制 request（messages/tools/system/model）
- llm_stream: 录制每个流式事件
- tool_dispatch: 录制工具分发信息
- round_end: flush 到 DB

trace 数据在 round_end 时一次性写入 DB，避免每事件写一次。
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from een.sdk.db import crud
from een.sdk.db.engine import db_session
from een.sdk.harness import (
    LLMRequestContext,
    LLMStreamEvent,
    RoundEndContext,
    RoundStartContext,
    ToolDispatchContext,
    register_hook,
)

logger = logging.getLogger(__name__)


@dataclass
class _TraceBuffer:
    """单轮 trace 的内存缓冲。"""

    session_key: str = ""
    run_id: str = ""
    request: dict[str, Any] | None = None
    response_events: list[dict[str, Any]] = field(default_factory=list)
    tool_dispatches: list[dict[str, Any]] = field(default_factory=list)
    stream_error: str | None = None
    llm_config: dict[str, Any] = field(default_factory=dict)


# 进程内缓冲：{run_id -> _TraceBuffer}
_buffers: dict[str, _TraceBuffer] = {}


def install_trace_recorder() -> None:
    """注册 5 个 hook 录制 trace。在 SM lifespan 中调用。"""
    register_hook("round_start", _on_round_start)
    register_hook("llm_request", _on_llm_request)
    register_hook("llm_stream", _on_llm_stream)
    register_hook("tool_dispatch", _on_tool_dispatch)
    register_hook("round_end", _on_round_end)
    logger.info("trace recorder 已安装")


async def _on_round_start(ctx: RoundStartContext) -> None:
    """round_start：初始化缓冲。"""
    _buffers[ctx.run_id] = _TraceBuffer(
        session_key=ctx.session_key,
        run_id=ctx.run_id,
    )


async def _on_llm_request(ctx: LLMRequestContext) -> None:
    """llm_request：录制请求。"""
    buf = _buffers.get(ctx.run_id)
    if buf is None:
        return
    req = ctx.request
    buf.request = {
        "model": req.model,
        "messages": req.messages,
        "tools": req.tools,
        "system": req.system,
        "temperature": req.temperature,
        "max_tokens": req.max_tokens,
    }
    buf.llm_config = ctx.llm_config


async def _on_llm_stream(ctx: LLMStreamEvent) -> None:
    """llm_stream：录制每个流式事件。"""
    buf = _buffers.get(ctx.run_id)
    if buf is None:
        return
    ev = ctx.event
    buf.response_events.append(
        {
            "type": ev.type,
            "content": ev.content,
            "tool_call_id": ev.tool_call_id,
            "tool_name": ev.tool_name,
            "tool_arguments": ev.tool_arguments,
            "error": ev.error,
            "usage": ev.usage,
        }
    )
    if ev.type == "error" and ev.error:
        buf.stream_error = ev.error


async def _on_tool_dispatch(ctx: ToolDispatchContext) -> None:
    """tool_dispatch：录制工具分发信息。"""
    buf = _buffers.get(ctx.run_id)
    if buf is None:
        return
    buf.tool_dispatches.append(
        {
            "tool_name": ctx.tool_name,
            "arguments": ctx.arguments,
            "call_id": ctx.call_id,
            "server_url": ctx.server_url,
        }
    )


async def _on_round_end(ctx: RoundEndContext) -> None:
    """round_end：flush 到 DB。"""
    buf = _buffers.pop(ctx.run_id, None)
    if buf is None:
        return
    try:
        async with db_session() as db:
            # 计算 round_index
            round_index = await crud.count_traces_by_session(db, ctx.session_key)
            await crud.insert_trace(
                db,
                session_key=ctx.session_key,
                run_id=ctx.run_id,
                round_index=round_index,
                request=buf.request,
                response_events=buf.response_events,
                tool_calls=ctx.tool_calls or None,
                tool_results=buf.tool_dispatches or None,
                error=ctx.error or buf.stream_error,
                duration_ms=ctx.duration_ms,
                usage=ctx.usage,
                llm_config=ctx.llm_config or buf.llm_config or None,
            )
    except Exception as e:
        logger.exception("flush trace 到 DB 失败: %s", e)
