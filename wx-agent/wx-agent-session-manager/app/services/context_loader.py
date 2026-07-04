"""加载 LLM 上下文：system prompt + history + tool defs + expansions。"""
from __future__ import annotations

import json
import logging
from typing import Any

from een.sdk.db.engine import db_session
from een.sdk.db import crud
from een.sdk.agents.expansion import expander
from een.sdk.agents.tool import get_tool_entry, get_tool_groups

logger = logging.getLogger(__name__)


async def resolve_instructions(session_key: str) -> str:
    """组装 system prompt：所有 active 的 system_prompt_blocks 按 priority 拼接。"""
    async with db_session() as db:
        blocks = await crud.list_system_prompts(db, session_key)
    return "\n\n".join(b.content for b in blocks)


async def build_tool_defs_for_session(
    session_key: str,
) -> tuple[list[dict[str, Any]], list[str], dict[str, tuple[bool, int]]]:
    """构建 LLM 用的 tools 列表。

    返回 (tools_json, visible_tool_names, expansion_state)。

    流程：
    1. 查 session 的可用 tool_names（如果未设置，用全部 tool_registry）
    2. init_expansions 确保 DB 中有所有 group 的行
    3. tick 之前先 load 当前展开状态
    4. filter：折叠的 group 保留 group 工具，展开的保留子工具
    """
    await expander.init_expansions(session_key)
    expansion_state = await expander.load(session_key)

    async with db_session() as db:
        session_tools = await crud.get_session_tools(db, session_key)
        if not session_tools:
            # 用全部 tool_registry
            all_rows = await crud.list_tool_registry(db)
            all_names = [r.tool_name for r in all_rows]
        else:
            all_names = session_tools

    visible_names = expander.filter(all_names, expansion_state)

    # 转 OpenAI 风格 tools 定义
    async with db_session() as db:
        rows = await crud.list_tool_registry_by_names(db, visible_names)

    tools: list[dict[str, Any]] = []
    for r in rows:
        params = json.loads(r.parameters_json) if r.parameters_json else {
            "type": "object"
        }
        tools.append(
            {
                "type": "function",
                "function": {
                    "name": r.tool_name,
                    "description": r.description or "",
                    "parameters": params,
                },
            }
        )
    return tools, visible_names, expansion_state


async def load_history(session_key: str) -> list[dict[str, Any]]:
    """加载对话历史（compaction-aware）。

    返回 OpenAI messages 风格的列表。
    """
    async with db_session() as db:
        rows = await crud.load_history(db, session_key)
    messages: list[dict[str, Any]] = []
    for r in rows:
        if r.is_compaction:
            # 压缩消息作为 system 补充
            messages.append(
                {"role": "system", "content": f"[Previous conversation summary]\n{r.content}"}
            )
            continue
        if r.role == "user":
            # 有图片附件 → 构造 OpenAI 多模态 content 数组（text + image_url）
            if r.attachments_json:
                atts = json.loads(r.attachments_json)
                parts: list[dict[str, Any]] = [
                    {"type": "text", "text": r.content or ""}
                ]
                for a in atts:
                    if a.get("type") == "image":
                        parts.append(
                            {"type": "image_url", "image_url": {"url": a["data"]}}
                        )
                messages.append({"role": "user", "content": parts})
            else:
                messages.append({"role": "user", "content": r.content or ""})
        elif r.role == "assistant":
            msg: dict[str, Any] = {"role": "assistant"}
            if r.content:
                msg["content"] = r.content
            if r.tool_calls_json:
                msg["tool_calls"] = json.loads(r.tool_calls_json)
            messages.append(msg)
        elif r.role == "tool":
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": r.tool_call_id,
                    "content": r.content or "",
                }
            )
    return messages


def estimate_tokens(messages: list[dict[str, Any]]) -> int:
    """粗略估算 token 数（4 字符 ≈ 1 token）。"""
    total = 0
    for m in messages:
        content = m.get("content")
        if isinstance(content, str):
            total += len(content) // 4
        elif isinstance(content, list):
            # 多模态 content 数组（含图片 data URI），整体兜底估算
            total += len(json.dumps(content, ensure_ascii=False)) // 4
        if m.get("tool_calls"):
            total += len(json.dumps(m["tool_calls"])) // 4
    return total
