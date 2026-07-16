"""pending_messages 队列：enqueue + drain_all_pending。"""
from __future__ import annotations

import logging
from typing import Any

from een.sdk.db import crud
from een.sdk.db.engine import db_session

logger = logging.getLogger(__name__)


async def enqueue_pending(
    session_key: str,
    source: str,
    content: str,
    attachments: list[dict[str, Any]] | None = None,
) -> int:
    """入队 pending 消息，返回其 id。

    attachments：图片附件列表（data URI 等），pending → message 流转时携带。
    """
    async with db_session() as db:
        row = await crud.enqueue_pending(
            db, session_key, source, content, attachments=attachments
        )
    return row.id


async def drain_all_pending(session_key: str) -> list:
    """原子消费：返回所有刚 drain 的 pending 行。

    compact 类型会被优先排到前面（drain_all_pending 内部已处理排序）。
    """
    async with db_session() as db:
        return await crud.drain_all_pending(db, session_key)
