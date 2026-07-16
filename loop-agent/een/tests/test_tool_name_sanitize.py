"""工具名 sanitize 测试。

验证含点号的工具名（如 memory.read）在发给 LLM 前被转为合法格式
（memory_read），并返回 name_map 供 dispatch 反查原始名。

LLM provider（OpenAI/Anthropic/Bedrock）要求 function name 匹配
^[a-zA-Z0-9_-]{1,128}$，点号会被拒绝（HTTP 400 ValidationException）。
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


@pytest_asyncio.fixture
async def setup_db_with_session():
    """临时 DB + account + session。"""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name
    db_url = f"sqlite+aiosqlite:///{db_path}"
    await init_db(db_url)
    async with db_session() as db:
        acc = await crud.create_account(db, "test-acc")
        await crud.create_session(db, "test-session", acc.id)
    yield db_url
    try:
        os.unlink(db_path)
    except OSError:
        pass


def test_sanitize_tool_name():
    """点号等非法字符替换为下划线，合法名不变。"""
    from app.services.context_loader import _sanitize_tool_name

    assert _sanitize_tool_name("memory.read") == "memory_read"
    assert _sanitize_tool_name("process.start") == "process_start"
    # 合法名不变
    assert _sanitize_tool_name("read") == "read"
    assert _sanitize_tool_name("display_image") == "display_image"
    # 多个非法字符
    assert _sanitize_tool_name("a.b.c") == "a_b_c"
    # 冒号、空格等也替换
    assert _sanitize_tool_name("a:b c") == "a_b_c"


@pytest.mark.asyncio
async def test_build_tool_defs_sanitizes_names(setup_db_with_session):
    """build_tool_defs_for_session 把含点号工具名 sanitize，并返回 name_map。"""
    async with db_session() as db:
        await crud.upsert_tool_registry(
            db, "memory.read", server_url="http://cts",
            description="read memory", parameters={"type": "object"},
            tool_type="tool", group_key="memory",
        )
        await crud.upsert_tool_registry(
            db, "process.start", server_url="http://cts",
            description="start process", parameters={"type": "object"},
            tool_type="tool", group_key="process",
        )
        await crud.upsert_tool_registry(
            db, "read", server_url="http://cts",
            description="read file", parameters={"type": "object"},
            tool_type="tool",
        )

    from app.services.context_loader import build_tool_defs_for_session

    tools, visible_names, _, name_map = await build_tool_defs_for_session("test-session")
    names_in_tools = {t["function"]["name"] for t in tools}

    # 发给 LLM 的 name 不含点号，匹配 ^[a-zA-Z0-9_-]{1,128}$
    assert "memory_read" in names_in_tools
    assert "process_start" in names_in_tools
    assert "read" in names_in_tools
    assert all("." not in n for n in names_in_tools)

    # name_map 反查原始名（dispatch 用）
    assert name_map["memory_read"] == "memory.read"
    assert name_map["process_start"] == "process.start"
    assert name_map["read"] == "read"

    # visible_names 保留原始名（前端展示用）
    assert "memory.read" in visible_names
