"""Phase 4: Eval 框架测试。

验证：
- run_eval_case 检查 expected_tool_calls
- run_eval_case 检查 expected_text_contains
- run_eval_case 检查 max_rounds
- run_eval_suite 返回多结果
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
from een.sdk.harness import EvalCase, run_eval_case, run_eval_suite  # noqa: E402


@pytest_asyncio.fixture
async def setup_db_with_traces():
    """临时 DB + account + session + traces（含工具调用和文本）。"""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name
    db_url = f"sqlite+aiosqlite:///{db_path}"
    await init_db(db_url)
    async with db_session() as db:
        acc = await crud.create_account(db, "eval-acc")
        await crud.create_session(db, "eval-session", acc.id)
        # trace 1: 工具调用 + 文本
        await crud.insert_trace(
            db,
            session_key="eval-session",
            run_id="run-1",
            round_index=0,
            response_events=[
                {"type": "text_delta", "content": "让我查看 "},
                {"type": "text_delta", "content": "你的记忆。"},
                {
                    "type": "tool_call",
                    "tool_call_id": "c1",
                    "tool_name": "memory.read",
                    "tool_arguments": "{}",
                },
                {"type": "done", "usage": {"total_tokens": 50}},
            ],
            tool_calls=[
                {
                    "id": "c1",
                    "type": "function",
                    "function": {"name": "memory.read", "arguments": "{}"},
                }
            ],
            duration_ms=500,
            usage={"total_tokens": 50},
        )
        # trace 2: 纯文本回复
        await crud.insert_trace(
            db,
            session_key="eval-session",
            run_id="run-2",
            round_index=1,
            response_events=[
                {"type": "text_delta", "content": "根据记忆，你的名字是 Alice。"},
                {"type": "done"},
            ],
            duration_ms=300,
        )
    yield db_url
    try:
        os.unlink(db_path)
    except OSError:
        pass


@pytest.mark.asyncio
async def test_eval_tool_calls_pass(setup_db_with_traces):
    """expected_tool_calls 匹配时 pass。"""
    case = EvalCase(
        name="tool-check",
        session_key="eval-session",
        expected_tool_calls=["memory.read"],
    )
    result = await run_eval_case(case)
    assert result.passed is True
    assert "memory.read" in result.actual_tool_calls
    assert result.rounds == 2


@pytest.mark.asyncio
async def test_eval_tool_calls_fail(setup_db_with_traces):
    """expected_tool_calls 不匹配时 fail。"""
    case = EvalCase(
        name="tool-missing",
        session_key="eval-session",
        expected_tool_calls=["fs.write"],
    )
    result = await run_eval_case(case)
    assert result.passed is False
    assert any("fs.write" in e for e in result.errors)


@pytest.mark.asyncio
async def test_eval_text_contains_pass(setup_db_with_traces):
    """expected_text_contains 匹配时 pass。"""
    case = EvalCase(
        name="text-check",
        session_key="eval-session",
        expected_text_contains=["Alice"],
    )
    result = await run_eval_case(case)
    assert result.passed is True
    assert "Alice" in result.actual_text


@pytest.mark.asyncio
async def test_eval_text_contains_fail(setup_db_with_traces):
    """expected_text_contains 不匹配时 fail。"""
    case = EvalCase(
        name="text-missing",
        session_key="eval-session",
        expected_text_contains=["Bob"],
    )
    result = await run_eval_case(case)
    assert result.passed is False
    assert any("Bob" in e for e in result.errors)


@pytest.mark.asyncio
async def test_eval_max_rounds_exceeded(setup_db_with_traces):
    """rounds 超过 max_rounds 时 fail。"""
    case = EvalCase(
        name="max-rounds",
        session_key="eval-session",
        max_rounds=1,
    )
    result = await run_eval_case(case)
    assert result.passed is False
    assert any("exceeds max" in e for e in result.errors)


@pytest.mark.asyncio
async def test_eval_suite(setup_db_with_traces):
    """run_eval_suite 返回多个结果。"""
    cases = [
        EvalCase(
            name="pass-case",
            session_key="eval-session",
            expected_tool_calls=["memory.read"],
        ),
        EvalCase(
            name="fail-case",
            session_key="eval-session",
            expected_tool_calls=["nonexistent.tool"],
        ),
    ]
    results = await run_eval_suite(cases)
    assert len(results) == 2
    assert results[0].passed is True
    assert results[1].passed is False


@pytest.mark.asyncio
async def test_eval_empty_session(setup_db_with_traces):
    """空 session 的 eval case。"""
    async with db_session() as db:
        acc = await crud.create_account(db, "empty-acc")
        await crud.create_session(db, "empty-session", acc.id)

    case = EvalCase(
        name="empty",
        session_key="empty-session",
        expected_tool_calls=[],
        max_rounds=5,
    )
    result = await run_eval_case(case)
    assert result.passed is True
    assert result.rounds == 0
