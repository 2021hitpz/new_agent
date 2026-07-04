"""上下文压缩：序列化旧消息 → LLM 生成摘要 → 保存 compaction 消息。"""
from __future__ import annotations

import json
import logging
from typing import Any

from een.sdk.db.engine import db_session
from een.sdk.db import crud, models
from een.sdk.llm.base import LLMRequest
from een.sdk.llm.factory import create_provider_from_config
from een.sdk.redis_client.client import get_redis

from .context_loader import load_history, estimate_tokens

logger = logging.getLogger(__name__)


COMPACT_SYSTEM = """你是上下文压缩器。请把给定的对话历史压缩为结构化摘要，包含：
- Goal: 用户的核心目标
- Progress: 已完成的工作
- Decisions: 关键决策
- Next Steps: 下一步建议
保持简洁，不超过 800 字。只输出摘要内容，不要其他解释。"""


async def _do_compact(session_key: str, llm_config: dict[str, Any]) -> str | None:
    """执行压缩。返回摘要内容，失败时返回 None。"""
    messages = await load_history(session_key)
    if not messages:
        return None
    # 把历史序列化为 markdown
    history_md = _serialize_messages_to_markdown(messages)
    if not history_md.strip():
        return None
    provider = create_provider_from_config(llm_config)
    req = LLMRequest(
        model=llm_config.get("model", "gpt-4o-mini"),
        messages=[
            {"role": "user", "content": f"请压缩以下对话历史：\n\n{history_md}"}
        ],
        system=COMPACT_SYSTEM,
        temperature=0.3,
        max_tokens=1024,
    )
    summary_parts: list[str] = []
    try:
        async for ev in provider.stream(req):
            if ev.type == "text_delta" and ev.content:
                summary_parts.append(ev.content)
            elif ev.type == "error":
                logger.error("压缩 LLM 调用失败: %s", ev.error)
                return None
    except Exception as e:
        logger.exception("压缩异常: %s", e)
        return None
    summary = "".join(summary_parts).strip()
    if not summary:
        return None
    # 保存为 compaction 消息，记录新的 cutoff_seq
    async with db_session() as db:
        # 当前最大 seq 作为 cutoff
        latest_seq = await crud.next_seq(db, session_key) - 1
        cutoff = latest_seq
        await crud.add_message(
            db,
            session_key=session_key,
            role="compaction",
            content=summary,
            is_compaction=True,
            cutoff_seq=cutoff,
        )
        await crud.set_cutoff_seq(db, session_key, cutoff)
    return summary


def _serialize_messages_to_markdown(messages: list[dict[str, Any]]) -> str:
    """把 OpenAI messages 序列化为 markdown。"""
    lines: list[str] = []
    for m in messages:
        role = m.get("role", "?").upper()
        content = m.get("content", "")
        if isinstance(content, list):
            content = json.dumps(content, ensure_ascii=False)
        lines.append(f"### {role}")
        lines.append(str(content))
        if m.get("tool_calls"):
            for tc in m["tool_calls"]:
                fn = tc.get("function", {})
                lines.append(
                    f"  [tool_call] {fn.get('name')}({fn.get('arguments')})"
                )
        lines.append("")
    return "\n".join(lines)


async def maybe_compact(
    session_key: str, llm_config: dict[str, Any], threshold: int = 12000
) -> bool:
    """检查是否需要压缩，需要则执行。返回是否执行了压缩。"""
    messages = await load_history(session_key)
    if not messages:
        return False
    tokens = estimate_tokens(messages)
    if tokens < threshold:
        return False
    logger.info("触发上下文压缩 session=%s tokens=%d", session_key, tokens)
    summary = await _do_compact(session_key, llm_config)
    if summary is None:
        return False
    # 通过 Redis pub/sub 通知前端
    rc = get_redis()
    await rc.publish_event(
        session_key,
        {"type": "compaction", "summary": summary[:500], "tokens_before": tokens},
    )
    return True
