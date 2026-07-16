"""加载 LLM 上下文：system prompt + history + tool defs + expansions。"""
from __future__ import annotations

import json
import logging
import os
import re
from pathlib import Path
from typing import Any

from een.sdk.agents.expansion import expander
from een.sdk.db import crud
from een.sdk.db.engine import db_session
from een.utils.config import load_config

logger = logging.getLogger(__name__)

# ──────────────── 基础系统提示词（从文件读取，始终注入）────────────────

_BASE_SYSTEM_PROMPT_PATH = Path(__file__).parent.parent / "base_system_prompt.md"
with open(_BASE_SYSTEM_PROMPT_PATH, encoding="utf-8") as _f:
    _BASE_SYSTEM_PROMPT = _f.read()


async def resolve_instructions(session_key: str) -> str:
    """组装 system prompt：base_system_prompt.md + soul.md + system_prompt_blocks。

    层级：
    1. base_system_prompt.md — 文件，固定基础提示（图片说明、工作方式等）
    2. soul.md — 数据库 sessions.soul_md，per-session 定义角色/语气/人设
    3. system_prompt_blocks — 数据库，额外动态指令（按 priority 排序）
    """
    async with db_session() as db:
        blocks = await crud.list_system_prompts(db, session_key)
        session = await crud.get_session(db, session_key)
    parts = [_BASE_SYSTEM_PROMPT]
    if session and session.soul_md:
        parts.append(session.soul_md)
    parts.extend(b.content for b in blocks)
    return "\n\n".join(parts)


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

        # 水合：把 session_tools 中的 group 名展开为其子工具
        # 否则展开 group 后子工具不在 all_names 中，filter 无法让它们出现
        if all_names:
            from een.sdk.db.models import ToolRegistryRow
            from sqlalchemy import select
            children_res = await db.execute(
                select(ToolRegistryRow.tool_name).where(
                    ToolRegistryRow.group_key.in_(all_names),
                    ToolRegistryRow.tool_type == "tool",
                )
            )
            children = [r[0] for r in children_res.all()]
            all_names = list(dict.fromkeys(all_names + children))  # 去重保序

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
            tool_calls = json.loads(r.tool_calls_json) if r.tool_calls_json else None
            content = r.content or ""
            # 跳过完全空的 assistant 消息（历史空回复 bug 的脏数据残留）：
            # 既无文本又无 tool_calls，发给 LLM 会触发 MissingParameter: input.content
            if not content and not tool_calls:
                continue
            msg: dict[str, Any] = {"role": "assistant", "content": content}
            if tool_calls:
                msg["tool_calls"] = tool_calls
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


# ──────────────── LLM 配置解析 ────────────────

_ENV_PATTERN = re.compile(r"\$\{(\w+)\}")


def _resolve_env_vars(value: Any) -> Any:
    """递归解析 config 中的 ${ENV_VAR} 引用。

    从环境变量读取值替换占位符。环境变量不存在时保留原占位符。
    """
    if isinstance(value, str):
        return _ENV_PATTERN.sub(
            lambda m: os.environ.get(m.group(1), m.group(0)), value
        )
    if isinstance(value, dict):
        return {k: _resolve_env_vars(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_resolve_env_vars(v) for v in value]
    return value


def _load_global_llm_config() -> dict[str, Any]:
    """加载 llm_config.yaml 的全局默认 provider 配置。

    优先级：llm_config.yaml 的 default 指向的 provider > 第一个 provider > 环境变量 fallback。
    """
    cfg = load_config("llm_config.yaml", env_var="LLM_CONFIG_FILE")
    providers = cfg.get("providers", {}) or {}
    default_name = cfg.get("default", os.environ.get("LLM_DEFAULT_PROVIDER", "default"))
    if default_name and default_name in providers:
        base = dict(providers[default_name])
    elif providers:
        base = dict(next(iter(providers.values())))
    else:
        # fallback 到环境变量
        base = {
            "provider": os.environ.get("LLM_PROVIDER", "openai"),
            "api_key": os.environ.get("LLM_API_KEY", ""),
            "base_url": os.environ.get(
                "LLM_BASE_URL", "https://api.openai.com/v1"
            ),
            "model": os.environ.get("LLM_MODEL", "gpt-4o-mini"),
        }
    return _resolve_env_vars(base)


async def resolve_llm_config(session_key: str) -> dict[str, Any]:
    """解析 session 的 LLM 配置。

    优先级：session.model_config_json（JSON 解析后与全局合并）>
            llm_config.yaml 的 default provider > 环境变量 fallback。

    session 配置与全局合并时 session 优先（浅合并，不递归）。
    """
    base = _load_global_llm_config()
    async with db_session() as db:
        session = await crud.get_session(db, session_key)
    if session and session.model_config_json:
        try:
            session_cfg = json.loads(session.model_config_json)
            if isinstance(session_cfg, dict):
                merged = dict(base)
                merged.update(session_cfg)
                return _resolve_env_vars(merged)
        except json.JSONDecodeError:
            logger.warning(
                "session %s 的 model_config_json 解析失败，使用全局配置",
                session_key,
            )
    return base
