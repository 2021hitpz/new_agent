"""Phase 4: ReplayProvider 测试。

验证：
- ReplayProvider 从事件序列回放
- 多轮调用递增
- 序列用完后返回 done
- load_trace_for_replay 从 DB 加载
"""
from __future__ import annotations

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
from een.sdk.harness.replay import ReplayProvider, load_trace_for_replay  # noqa: E402
from een.sdk.llm.base import LLMRequest  # noqa: E402


@pytest.mark.asyncio
async def test_replay_provider_streams_events():
    """ReplayProvider 从事件序列回放。"""
    sequences = [
        [
            {"type": "text_delta", "content": "hello "},
            {"type": "text_delta", "content": "world"},
            {"type": "done", "usage": {"total_tokens": 10}},
        ],
        [
            {"type": "text_delta", "content": "second round"},
            {"type": "done"},
        ],
    ]
    provider = ReplayProvider(sequences)
    req = LLMRequest(model="replay", messages=[])

    # 第一轮
    events = []
    async for ev in provider.stream(req):
        events.append(ev)
    assert events[0].type == "text_delta"
    assert events[0].content == "hello "
    assert events[1].content == "world"
    assert events[2].type == "done"
    assert events[2].usage["total_tokens"] == 10

    # 第二轮
    events = []
    async for ev in provider.stream(req):
        events.append(ev)
    assert events[0].content == "second round"
    assert events[1].type == "done"

    # 第三轮（序列用完）
    events = []
    async for ev in provider.stream(req):
        events.append(ev)
    assert events[0].type == "done"


@pytest.mark.asyncio
async def test_replay_provider_tool_call_events():
    """ReplayProvider 回放 tool_call 事件。"""
    sequences = [
        [
            {
                "type": "tool_call",
                "tool_call_id": "c1",
                "tool_name": "echo",
                "tool_arguments": '{"text":"hi"}',
            },
            {"type": "done"},
        ],
    ]
    provider = ReplayProvider(sequences)
    req = LLMRequest(model="replay", messages=[])

    events = []
    async for ev in provider.stream(req):
        events.append(ev)
    assert events[0].type == "tool_call"
    assert events[0].tool_name == "echo"
    assert events[0].tool_call_id == "c1"


@pytest_asyncio.fixture
async def setup_db_with_traces():
    """临时 DB + account + session + traces。"""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name
    db_url = f"sqlite+aiosqlite:///{db_path}"
    await init_db(db_url)
    async with db_session() as db:
        acc = await crud.create_account(db, "replay-acc")
        await crud.create_session(db, "replay-session", acc.id)
        # 插入 2 条 trace
        await crud.insert_trace(
            db,
            session_key="replay-session",
            run_id="run-1",
            round_index=0,
            response_events=[
                {"type": "text_delta", "content": "first "},
                {"type": "done"},
            ],
        )
        await crud.insert_trace(
            db,
            session_key="replay-session",
            run_id="run-2",
            round_index=1,
            response_events=[
                {"type": "text_delta", "content": "second"},
                {"type": "done"},
            ],
        )
    yield db_url
    try:
        os.unlink(db_path)
    except OSError:
        pass


@pytest.mark.asyncio
async def test_load_trace_for_replay(setup_db_with_traces):
    """load_trace_for_replay 从 DB 加载事件序列。"""
    sequences = await load_trace_for_replay("replay-session")
    assert len(sequences) == 2
    assert sequences[0][0]["content"] == "first "
    assert sequences[1][0]["content"] == "second"


@pytest.mark.asyncio
async def test_replay_from_loaded_trace(setup_db_with_traces):
    """从 DB 加载 trace 后用 ReplayProvider 回放。"""
    sequences = await load_trace_for_replay("replay-session")
    provider = ReplayProvider(sequences)
    req = LLMRequest(model="replay", messages=[])

    # 第一轮
    events = []
    async for ev in provider.stream(req):
        events.append(ev)
    assert events[0].content == "first "

    # 第二轮
    events = []
    async for ev in provider.stream(req):
        events.append(ev)
    assert events[0].content == "second"
