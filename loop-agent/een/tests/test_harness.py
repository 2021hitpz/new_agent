"""Phase 0: Hook 框架测试。

验证：
- register_hook + fire_hooks 顺序调用
- 异常隔离：一个 hook 抛异常不影响其他
- LLMRequestContext.request 可改写
- clear_hooks 清除指定/全部
"""
from __future__ import annotations

import pytest
from een.sdk.harness import (
    LLMRequestContext,
    LLMStreamEvent,
    RoundEndContext,
    RoundStartContext,
    ToolDispatchContext,
    clear_hooks,
    fire_hooks,
    register_hook,
)
from een.sdk.llm.base import LLMRequest, StreamEvent


@pytest.mark.asyncio
async def test_round_start_hook_called():
    """round_start hook 被调用且可读取 ctx。"""
    called = []

    async def hook(ctx: RoundStartContext):
        called.append(ctx.run_id)

    register_hook("round_start", hook)
    await fire_hooks(
        "round_start",
        RoundStartContext(session_key="s1", run_id="r1", started_at=100),
    )
    assert called == ["r1"]


@pytest.mark.asyncio
async def test_hooks_called_in_order():
    """多个 hook 按注册顺序执行。"""
    order = []

    async def hook_a(ctx):
        order.append("a")

    async def hook_b(ctx):
        order.append("b")

    async def hook_c(ctx):
        order.append("c")

    register_hook("round_end", hook_a)
    register_hook("round_end", hook_b)
    register_hook("round_end", hook_c)
    await fire_hooks(
        "round_end",
        RoundEndContext(session_key="s1", run_id="r1"),
    )
    assert order == ["a", "b", "c"]


@pytest.mark.asyncio
async def test_exception_isolation():
    """一个 hook 抛异常，后续 hook 仍执行。"""
    called = []

    async def hook_ok_first(ctx):
        called.append("first")

    async def hook_bad(ctx):
        called.append("bad")
        raise RuntimeError("boom")

    async def hook_ok_last(ctx):
        called.append("last")

    register_hook("round_start", hook_ok_first)
    register_hook("round_start", hook_bad)
    register_hook("round_start", hook_ok_last)
    await fire_hooks(
        "round_start",
        RoundStartContext(session_key="s1", run_id="r1"),
    )
    assert called == ["first", "bad", "last"]


@pytest.mark.asyncio
async def test_llm_request_context_mutable():
    """LLMRequestContext 的 request 可被 hook 改写。"""
    req = LLMRequest(model="gpt-4o", messages=[{"role": "user", "content": "hi"}])

    async def rewrite_hook(ctx: LLMRequestContext):
        # hook 修改 temperature
        ctx.request.temperature = 0.1
        return ctx

    register_hook("llm_request", rewrite_hook)
    result = await fire_hooks(
        "llm_request",
        LLMRequestContext(
            session_key="s1", run_id="r1", request=req, llm_config={"model": "gpt-4o"}
        ),
    )
    assert result.request.temperature == 0.1


@pytest.mark.asyncio
async def test_llm_stream_hook_receives_event():
    """llm_stream hook 接收 StreamEvent。"""
    events = []

    async def hook(ctx: LLMStreamEvent):
        events.append(ctx.event.type)

    register_hook("llm_stream", hook)
    ev = StreamEvent(type="text_delta", content="hello")
    await fire_hooks(
        "llm_stream",
        LLMStreamEvent(session_key="s1", run_id="r1", event=ev),
    )
    assert events == ["text_delta"]


@pytest.mark.asyncio
async def test_tool_dispatch_hook():
    """tool_dispatch hook 接收工具调用上下文。"""
    received = []

    async def hook(ctx: ToolDispatchContext):
        received.append((ctx.tool_name, ctx.call_id))

    register_hook("tool_dispatch", hook)
    await fire_hooks(
        "tool_dispatch",
        ToolDispatchContext(
            session_key="s1",
            run_id="r1",
            tool_name="fs.read",
            call_id="c1",
            arguments={"path": "/tmp"},
            server_url="http://cts:38083",
        ),
    )
    assert received == [("fs.read", "c1")]


@pytest.mark.asyncio
async def test_clear_hooks_specific_point():
    """clear_hooks(point) 只清除指定埋点。"""
    called_start = []
    called_end = []

    async def hook_start(ctx):
        called_start.append("start")

    async def hook_end(ctx):
        called_end.append("end")

    register_hook("round_start", hook_start)
    register_hook("round_end", hook_end)
    clear_hooks("round_start")
    await fire_hooks(
        "round_start",
        RoundStartContext(session_key="s1", run_id="r1"),
    )
    await fire_hooks(
        "round_end",
        RoundEndContext(session_key="s1", run_id="r1"),
    )
    assert called_start == []
    assert called_end == ["end"]


@pytest.mark.asyncio
async def test_fire_hooks_no_hooks_returns_ctx():
    """没有注册 hook 时，fire_hooks 原样返回 ctx。"""
    ctx = RoundStartContext(session_key="s1", run_id="r1")
    result = await fire_hooks("round_start", ctx)
    assert result is ctx
