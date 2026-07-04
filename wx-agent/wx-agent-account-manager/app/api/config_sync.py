"""读取 app_config.yaml，同步 default_tools + system_prompt 到所有 session。"""
from __future__ import annotations

import logging

from fastapi import APIRouter
from pydantic import BaseModel

from een.sdk.db.engine import db_session
from een.sdk.db import crud
from een.sdk.db.models import SessionRow
from een.utils.config import load_config
from sqlalchemy import select

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1")


class SyncResp(BaseModel):
    ok: bool
    sessions_updated: int
    default_tools: list[str]
    system_prompt_blocks: int


@router.post("/config/sync", response_model=SyncResp)
async def sync_config() -> SyncResp:
    """读取 config/app_config.yaml，把 default_tools + system_prompt 同步到所有 session。

    app_config.yaml 示例：
        default_tools:
          - read
          - write
          - exec
        system_prompt_blocks:
          - priority: 0
            content: |
              你是一个企业级 AI Agent ...
    """
    cfg = load_config("app_config.yaml", env_var="APP_CONFIG")
    default_tools = cfg.get("default_tools", []) or []
    prompt_blocks = cfg.get("system_prompt_blocks", []) or []
    updated = 0
    async with db_session() as db:
        res = await db.execute(
            select(SessionRow).where(SessionRow.is_deleted == False)  # noqa: E712
        )
        sessions = list(res.scalars().all())
        for s in sessions:
            if default_tools:
                await crud.set_session_tools(db, s.key, list(default_tools))
            # 简化：每个 session 同步同样的 prompt blocks（实际生产可能按 account 区分）
            for blk in prompt_blocks:
                await crud.add_system_prompt(
                    db,
                    s.key,
                    blk.get("content", ""),
                    priority=int(blk.get("priority", 0)),
                )
            updated += 1
    return SyncResp(
        ok=True,
        sessions_updated=updated,
        default_tools=default_tools,
        system_prompt_blocks=len(prompt_blocks),
    )


@router.get("/config")
async def get_config() -> dict:
    cfg = load_config("app_config.yaml", env_var="APP_CONFIG")
    return cfg
