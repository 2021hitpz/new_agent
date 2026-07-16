"""Phase 2: Trace 持久化测试。

验证：
- 模拟完整 round（fire 5 个 hook）后 DB 中 trace 完整
- trace 包含 request + response_events + tool_calls + usage
- round_index 递增
- 多轮 trace 都持久化
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

import pytest
import pytest_asyncio

# 添加 session-manager 服务到 path
_SM_DIR = str(Path(__file__).parent.parent.parent / "loop-agent-session-manager")
if _SM_DIR not in sys.path:
    sys.path.insert(0, _SM_DIR)

from een.sdk.db import crud  # noqa: E402
from een.sdk.db.engine import db_session, init_db  # noqa: E402
from een.sdk.harness import (  # noqa: E402
    LLMRequestContext,
    LLMStreamEvent,
    RoundEndContext,
    RoundStartContext,
    ToolDispatchContext,
    clear_hooks,
    fire_hooks,
)
from een.sdk.llm.base import LLMRequest, StreamEvent  # noqa: E402


@pytest_asyncio.fixture
async def setup_db_with_session():
    """临时 DB + account + session。"""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name
    db_url = f"sqlite+aiosqlite:///{db_path}"
    await init_db(db_url)
    async with db_session() as db:
        acc = await crud.create_account(db, "trace-test-acc")
        await crud.create_session(db, "trace-session", acc.id)
    yield db_url
    try:
        os.unlink(db_path)
    except OSError:
        pass


@pytest.mark.asyncio
async def test_trace_persisted_after_round(setup_db_with_session):
    """模拟完整 round，验证 DB 中 trace 完整。"""
    clear_hooks()
    from app.services.trace_recorder import install_trace_recorder

    install_trace_recorder()

    run_id = "test-run-001"

    # 1. round_start
    await fire_hooks(
        "round_start",
        RoundStartContext(
            session_key="trace-session",
            run_id=run_id,
            started_at=1000,
        ),
    )

    # 2. llm_request
    req = LLMRequest(
        model="gpt-4o",
        messages=[{"role": "user", "content": "hello"}],
        tools=[{"type": "function", "function": {"name": "echo"}}],
        system="you are helpful",
        temperature=0.7,
    )
    await fire_hooks(
        "llm_request",
        LLMRequestContext(
            session_key="trace-session",
            run_id=run_id,
            request=req,
            llm_config={"provider": "openai", "model": "gpt-4o"},
        ),
    )

    # 3. llm_stream (几个事件)
    for ev in [
        StreamEvent(type="text_delta", content="hello "),
        StreamEvent(type="text_delta", content="world"),
        StreamEvent(type="tool_call", tool_call_id="c1", tool_name="echo", tool_arguments='{"text":"hi"}'),
        StreamEvent(type="done", usage={"total_tokens": 50, "prompt_tokens": 20, "completion_tokens": 30}),
    ]:
        await fire_hooks(
            "llm_stream",
            LLMStreamEvent(
                session_key="trace-session",
                run_id=run_id,
                event=ev,
            ),
        )

    # 4. tool_dispatch
    await fire_hooks(
        "tool_dispatch",
        ToolDispatchContext(
            session_key="trace-session",
            run_id=run_id,
            tool_name="echo",
            arguments={"text": "hi"},
            call_id="c1",
            server_url="http://cts:38083",
        ),
    )

    # 5. round_end
    await fire_hooks(
        "round_end",
        RoundEndContext(
            session_key="trace-session",
            run_id=run_id,
            assistant_text="hello world",
            tool_calls=[
                {
                    "id": "c1",
                    "type": "function",
                    "function": {"name": "echo", "arguments": '{"text":"hi"}'},
                }
            ],
            duration_ms=500,
            usage={"total_tokens": 50},
            llm_config={"provider": "openai", "model": "gpt-4o"},
        ),
    )

    # 验证 DB
    async with db_session() as db:
        traces = await crud.list_traces_by_session(db, "trace-session")
    assert len(traces) == 1
    t = traces[0]
    assert t.run_id == run_id
    assert t.round_index == 0
    assert t.duration_ms == 500
    assert t.error is None

    # request
    req_data = json.loads(t.request_json)
    assert req_data["model"] == "gpt-4o"
    assert req_data["system"] == "you are helpful"
    assert len(req_data["messages"]) == 1

    # response_events
    events = json.loads(t.response_events_json)
    assert len(events) == 4
    assert events[0]["type"] == "text_delta"
    assert events[2]["type"] == "tool_call"
    assert events[3]["type"] == "done"
    assert events[3]["usage"]["total_tokens"] == 50

    # tool_calls
    tc = json.loads(t.tool_calls_json)
    assert len(tc) == 1
    assert tc[0]["function"]["name"] == "echo"

    # tool_results (dispatches)
    tr = json.loads(t.tool_results_json)
    assert len(tr) == 1
    assert tr[0]["tool_name"] == "echo"
    assert tr[0]["call_id"] == "c1"

    # usage
    usage = json.loads(t.usage_json)
    assert usage["total_tokens"] == 50

    # llm_config
    cfg = json.loads(t.llm_config_json)
    assert cfg["model"] == "gpt-4o"


@pytest.mark.asyncio
async def test_trace_round_index_increments(setup_db_with_session):
    """多轮 trace 的 round_index 递增。"""
    clear_hooks()
    from app.services.trace_recorder import install_trace_recorder

    install_trace_recorder()

    for i in range(3):
        run_id = f"run-{i}"
        await fire_hooks(
            "round_start",
            RoundStartContext(session_key="trace-session", run_id=run_id),
        )
        await fire_hooks(
            "llm_request",
            LLMRequestContext(
                session_key="trace-session",
                run_id=run_id,
                request=LLMRequest(model="gpt-4o", messages=[]),
                llm_config={},
            ),
        )
        await fire_hooks(
            "llm_stream",
            LLMStreamEvent(
                session_key="trace-session",
                run_id=run_id,
                event=StreamEvent(type="done"),
            ),
        )
        await fire_hooks(
            "round_end",
            RoundEndContext(session_key="trace-session", run_id=run_id),
        )

    async with db_session() as db:
        traces = await crud.list_traces_by_session(db, "trace-session")
    assert len(traces) == 3
    assert traces[0].round_index == 0
    assert traces[1].round_index == 1
    assert traces[2].round_index == 2


@pytest.mark.asyncio
async def test_trace_error_recorded(setup_db_with_session):
    """stream error 被记录到 trace。"""
    clear_hooks()
    from app.services.trace_recorder import install_trace_recorder

    install_trace_recorder()

    run_id = "err-run"
    await fire_hooks(
        "round_start",
        RoundStartContext(session_key="trace-session", run_id=run_id),
    )
    await fire_hooks(
        "llm_request",
        LLMRequestContext(
            session_key="trace-session",
            run_id=run_id,
            request=LLMRequest(model="gpt-4o", messages=[]),
            llm_config={},
        ),
    )
    await fire_hooks(
        "llm_stream",
        LLMStreamEvent(
            session_key="trace-session",
            run_id=run_id,
            event=StreamEvent(type="error", error="LLM 429 rate limit"),
        ),
    )
    await fire_hooks(
        "round_end",
        RoundEndContext(session_key="trace-session", run_id=run_id, error="LLM 429 rate limit"),
    )

    async with db_session() as db:
        t = await crud.get_trace_by_run_id(db, run_id)
    assert t is not None
    assert t.error == "LLM 429 rate limit"
