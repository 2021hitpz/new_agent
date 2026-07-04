"""超时恢复守护：每 30s 轮询卡住的 session 并恢复。"""
from __future__ import annotations

import asyncio
import logging

from een.sdk.db.engine import db_session
from een.sdk.db import crud
from een.sdk.redis_client.client import get_redis

from .runner import launch_llm_round

logger = logging.getLogger(__name__)


async def poll_once(stuck_threshold: int = 120) -> int:
    """轮询一次。返回恢复的 session 数量。"""
    async with db_session() as db:
        stuck = await crud.find_stuck_sessions(db, stuck_threshold)
    if not stuck:
        return 0
    count = 0
    for s in stuck:
        logger.warning(
            "检测到卡住的 session: %s, 已 waiting %ds+, 尝试恢复",
            s.key, stuck_threshold,
        )
        # 给每个卡住的 session 写入超时提示消息
        async with db_session() as db:
            await crud.add_message(
                db,
                session_key=s.key,
                role="user",
                content="[系统] 上一次工具调用超时未返回，已自动恢复。请检查工具状态并继续。",
            )
        try:
            await launch_llm_round(s.key, stop_if_no_pending=False)
            count += 1
        except Exception as e:
            logger.exception("恢复 session %s 失败: %s", s.key, e)
    return count


async def run_timeout_daemon(
    interval: int = 30, stuck_threshold: int = 120
) -> None:
    """持续运行的超时恢复守护。在 app lifespan 中启动。"""
    logger.info("超时恢复守护启动 interval=%ds threshold=%ds", interval, stuck_threshold)
    while True:
        try:
            n = await poll_once(stuck_threshold)
            if n > 0:
                logger.info("超时恢复: 恢复了 %d 个 session", n)
        except Exception as e:
            logger.exception("超时恢复轮询异常: %s", e)
        await asyncio.sleep(interval)
