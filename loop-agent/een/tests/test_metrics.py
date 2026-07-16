"""Phase 5: Prometheus 指标测试。

验证：
- fire_hooks 后 prometheus 指标递增
- generate_metrics() 返回 Prometheus exposition 格式
"""
from __future__ import annotations

import pytest
from een.sdk.harness import (
    LLMStreamEvent,
    RoundEndContext,
    RoundStartContext,
    ToolDispatchContext,
    fire_hooks,
)
from een.sdk.llm.base import StreamEvent
from een.sdk.observability.metrics import (
    generate_metrics,
    install_metrics_hooks,
)


@pytest.mark.asyncio
async def test_metrics_install_and_fire():
    """安装 metrics hooks 后 fire_hooks 使指标递增。"""
    install_metrics_hooks()

    # fire round_start
    await fire_hooks(
        "round_start",
        RoundStartContext(session_key="metrics-test", run_id="r1"),
    )

    # fire llm_stream with usage
    await fire_hooks(
        "llm_stream",
        LLMStreamEvent(
            session_key="metrics-test",
            run_id="r1",
            event=StreamEvent(
                type="done",
                usage={"prompt_tokens": 100, "completion_tokens": 50},
            ),
        ),
    )

    # fire tool_dispatch
    await fire_hooks(
        "tool_dispatch",
        ToolDispatchContext(
            session_key="metrics-test",
            run_id="r1",
            tool_name="test.tool",
        ),
    )

    # fire round_end
    await fire_hooks(
        "round_end",
        RoundEndContext(
            session_key="metrics-test",
            run_id="r1",
            duration_ms=500,
        ),
    )

    # 验证 generate_metrics 输出包含指标
    metrics_output = generate_metrics().decode("utf-8")
    assert "loop_agent_rounds_total" in metrics_output
    assert "loop_agent_tool_calls_total" in metrics_output
    assert "loop_agent_llm_tokens_total" in metrics_output
    assert "loop_agent_round_duration_seconds" in metrics_output


@pytest.mark.asyncio
async def test_metrics_round_failed():
    """round_end 有 error 时递增 rounds_failed。"""
    install_metrics_hooks()

    await fire_hooks(
        "round_start",
        RoundStartContext(session_key="fail-test", run_id="r2"),
    )
    await fire_hooks(
        "round_end",
        RoundEndContext(
            session_key="fail-test",
            run_id="r2",
            error="something went wrong",
        ),
    )

    metrics_output = generate_metrics().decode("utf-8")
    assert "loop_agent_rounds_failed" in metrics_output


def test_generate_metrics_returns_bytes():
    """generate_metrics() 返回 bytes（Prometheus exposition 格式）。"""
    result = generate_metrics()
    assert isinstance(result, bytes)
    assert len(result) > 0


@pytest.mark.asyncio
async def test_metrics_idempotent_install():
    """多次调用 install_metrics_hooks 不重复注册。"""
    install_metrics_hooks()
    hook_count_before = len(__import__("een.sdk.harness.registry", fromlist=["_hooks"])._hooks["round_start"])
    install_metrics_hooks()
    hook_count_after = len(__import__("een.sdk.harness.registry", fromlist=["_hooks"])._hooks["round_start"])
    assert hook_count_before == hook_count_after
