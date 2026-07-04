"""een SDK 关键单元测试。"""
import asyncio
import os
import sys
import tempfile
from pathlib import Path

import pytest
import pytest_asyncio

# 确保能找到 een 包
sys.path.insert(0, str(Path(__file__).parent.parent))

from een.sdk.db.engine import init_db, db_session
from een.sdk.db import crud, models
from een.sdk.agents.tool import (
    tool,
    get_registered_tools,
    get_tool_entry,
    register_tool_group,
    get_tool_groups,
)
from een.sdk.agents.models import ToolParams, ToolResult
from een.sdk.agents.expansion import ToolGroupExpander


@pytest_asyncio.fixture
async def setup_db():
    """临时 SQLite DB。"""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name
    db_url = f"sqlite+aiosqlite:///{db_path}"
    await init_db(db_url)
    yield db_url
    try:
        os.unlink(db_path)
    except OSError:
        pass


# ──────────────── DB / CRUD ────────────────
@pytest.mark.asyncio
async def test_account_session_cascade(setup_db):
    """Account → Session cascade env_vars。"""
    async with db_session() as db:
        acc = await crud.create_account(db, "test-acc")
        await crud.set_account_env(db, acc.id, "FOO", "bar")
    # 创建 session
    async with db_session() as db:
        session = await crud.create_session(db, "sess-key", acc.id)
        # 手动 cascade
        env = await crud.get_account_env_vars(db, acc.id)
        for k, v in env.items():
            await crud.set_session_env(db, "sess-key", k, v)
    # 验证
    async with db_session() as db:
        env = await crud.get_session_env_vars(db, "sess-key")
    assert env == {"FOO": "bar"}


@pytest.mark.asyncio
async def test_pending_drain_atomic(setup_db):
    """drain_all_pending 原子消费。"""
    async with db_session() as db:
        await crud.create_session(db, "k1", (await crud.create_account(db, "a1")).id)
    # 入队 3 条
    await crud.enqueue_pending(None, "k1", "send", "msg1") if False else None
    async with db_session() as db:
        await crud.enqueue_pending(db, "k1", "send", "msg1")
        await crud.enqueue_pending(db, "k1", "notify", "msg2")
        await crud.enqueue_pending(db, "k1", "compact", "msg3")
    # drain
    async with db_session() as db:
        rows = await crud.drain_all_pending(db, "k1")
    assert len(rows) == 3
    # compact 应该排第一
    assert rows[0].source == "compact"
    # 再次 drain 应为空
    async with db_session() as db:
        rows = await crud.drain_all_pending(db, "k1")
    assert len(rows) == 0


@pytest.mark.asyncio
async def test_history_cutoff_seq(setup_db):
    """load_history 跳过 cutoff 之前的消息。"""
    async with db_session() as db:
        acc = await crud.create_account(db, "a")
        await crud.create_session(db, "sk", acc.id)
        # 写 5 条消息
        for i in range(5):
            await crud.add_message(db, "sk", "user", content=f"u{i}")
        # 设置 cutoff=3
        await crud.set_cutoff_seq(db, "sk", 3)
    # 加载历史
    async with db_session() as db:
        rows = await crud.load_history(db, "sk")
    # 应只返回 seq > 3 的，即 seq=4, 5
    assert len(rows) == 2
    assert rows[0].seq == 4
    assert rows[1].seq == 5


# ──────────────── @tool 装饰器 ────────────────
@pytest.mark.asyncio
async def test_tool_decorator_registers():
    """@tool 装饰器把工具注册到全局 registry。"""

    class EchoParams(ToolParams):
        text: str

    @tool(name="test.echo", description="echo")
    async def echo(params: EchoParams) -> ToolResult:
        return ToolResult(content=params.text)

    entry = get_tool_entry("test.echo")
    assert entry is not None
    assert entry.name == "test.echo"
    assert entry.handler is echo
    # parameters JSON Schema 应包含 text 字段
    assert "text" in entry.parameters.get("properties", {})
    # 实际调用
    result = await echo(EchoParams(text="hello"))
    assert result.content == "hello"


def test_tool_group_registration():
    """register_tool_group 注册工具组。"""
    entry = register_tool_group(
        "test-group", "测试组", ["test.echo", "test.ping"]
    )
    assert entry.tool_type == "group"
    assert entry.group_key == "test-group"
    groups = get_tool_groups()
    assert "test-group" in groups
    assert "test.echo" in groups["test-group"]


# ──────────────── ToolGroupExpander ────────────────
@pytest.mark.asyncio
async def test_expander_filter_logic(setup_db):
    """expander.filter 根据展开状态过滤工具集。"""
    # 注册 group
    register_tool_group(
        "memory-test", "测试 memory 组",
        ["memory-test.read", "memory-test.write"],
    )

    # 注册子工具
    class _P(ToolParams):
        pass

    @tool(name="memory-test.read", description="r", group="memory-test")
    async def _r(params: _P) -> ToolResult:
        return ToolResult(content="")

    @tool(name="memory-test.write", description="w", group="memory-test")
    async def _w(params: _P) -> ToolResult:
        return ToolResult(content="")

    expander = ToolGroupExpander()
    # 创建 session
    async with db_session() as db:
        acc = await crud.create_account(db, "a")
        await crud.create_session(db, "exp-sk", acc.id)
    await expander.init_expansions("exp-sk")
    # 初始状态：折叠
    state = await expander.load("exp-sk")
    assert state["memory-test"] == (False, 0)
    visible = expander.filter(
        ["memory-test", "memory-test.read", "memory-test.write"], state
    )
    # 折叠时：group 可见，子工具隐藏
    assert "memory-test" in visible
    assert "memory-test.read" not in visible
    assert "memory-test.write" not in visible

    # 展开
    await expander.expand("exp-sk", "memory-test")
    state = await expander.load("exp-sk")
    assert state["memory-test"] == (True, 5)
    visible = expander.filter(
        ["memory-test", "memory-test.read", "memory-test.write"], state
    )
    # 展开时：group 隐藏，子工具可见
    assert "memory-test" not in visible
    assert "memory-test.read" in visible
    assert "memory-test.write" in visible

    # tick 衰减
    for expected_remaining in [4, 3, 2, 1, 0]:
        await expander.tick("exp-sk")
        state = await expander.load("exp-sk")
        if expected_remaining > 0:
            assert state["memory-test"] == (True, expected_remaining)
        else:
            assert state["memory-test"] == (False, 0)


# ──────────────── Redis 分布式锁 ────────────────
@pytest.mark.asyncio
async def test_redis_lock():
    """Redis 分布式锁 SETNX 互斥。"""
    from een.sdk.redis_client.client import RedisClient

    rc = RedisClient()
    await rc.connect()
    try:
        # 第一次获取成功
        ok1 = await rc.try_acquire_session("lock-test", ttl_seconds=10)
        assert ok1 is True
        # 第二次获取失败
        ok2 = await rc.try_acquire_session("lock-test", ttl_seconds=10)
        assert ok2 is False
        # 释放
        await rc.release_session("lock-test")
        # 再获取成功
        ok3 = await rc.try_acquire_session("lock-test", ttl_seconds=10)
        assert ok3 is True
        await rc.release_session("lock-test")
    finally:
        await rc.close()


@pytest.mark.asyncio
async def test_redis_round_counter():
    """Redis round counter 原子 DECR。"""
    from een.sdk.redis_client.client import RedisClient

    rc = RedisClient()
    await rc.connect()
    try:
        await rc.set_round_count("sk-counter", "run1", 3)
        r1 = await rc.decr_round("sk-counter", "run1")
        r2 = await rc.decr_round("sk-counter", "run1")
        r3 = await rc.decr_round("sk-counter", "run1")
        assert r1 == 2
        assert r2 == 1
        assert r3 == 0
        await rc.cleanup_round("sk-counter", "run1")
    finally:
        await rc.close()


# ──────────────── LLM Stream 解析 ────────────────
def test_openai_sse_chunk_parsing():
    """OpenAI SSE chunk 解析 tool_call 累积。"""
    from een.sdk.llm.stream import parse_openai_sse_chunk

    tool_acc: dict = {}
    # 第一帧：tool_call 开始
    chunk1 = {
        "choices": [{
            "index": 0,
            "delta": {
                "tool_calls": [{
                    "index": 0,
                    "id": "call_1",
                    "function": {"name": "read", "arguments": ""},
                }]
            },
        }]
    }
    events = parse_openai_sse_chunk(chunk1, tool_acc)
    assert events == []  # 还在累积，无事件
    assert tool_acc[0]["name"] == "read"

    # 第二帧：参数增量
    chunk2 = {
        "choices": [{
            "index": 0,
            "delta": {
                "tool_calls": [{
                    "index": 0,
                    "function": {"arguments": '{"path":'},
                }]
            },
        }]
    }
    events = parse_openai_sse_chunk(chunk2, tool_acc)
    assert events == []
    assert tool_acc[0]["arguments"] == '{"path":'

    # 第三帧：参数完成
    chunk3 = {
        "choices": [{
            "index": 0,
            "delta": {
                "tool_calls": [{
                    "index": 0,
                    "function": {"arguments": ' "/tmp/a"}'},
                }]
            },
        }]
    }
    events = parse_openai_sse_chunk(chunk3, tool_acc)
    assert events == []

    # 第四帧：finish_reason
    chunk4 = {
        "choices": [{
            "index": 0,
            "delta": {},
            "finish_reason": "tool_calls",
        }],
        "usage": {"total_tokens": 100},
    }
    events = parse_openai_sse_chunk(chunk4, tool_acc)
    # 应该有 tool_call + done 两个事件
    assert any(e.type == "tool_call" for e in events)
    assert any(e.type == "done" for e in events)
    tc_event = next(e for e in events if e.type == "tool_call")
    assert tc_event.tool_name == "read"
    assert tc_event.tool_arguments == '{"path": "/tmp/a"}'
