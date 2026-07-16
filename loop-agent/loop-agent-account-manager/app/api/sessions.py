"""Session CRUD + config + fork。"""
from __future__ import annotations

import json
import secrets
from typing import Any

from een.sdk.db import crud
from een.sdk.db.engine import db_session
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..services.cascade import cascade_account_env_to_session

router = APIRouter(prefix="/api/v1")


def _gen_key() -> str:
    return secrets.token_hex(8)


class CreateSessionReq(BaseModel):
    account_id: int
    name: str | None = None
    worker_url: str | None = None
    model_settings: dict[str, Any] | None = None
    env_vars: dict[str, str] | None = None
    tools: list[str] | None = None
    system_prompt: str | None = None


class UpdateSessionConfigReq(BaseModel):
    worker_url: str | None = None
    model_settings: dict[str, Any] | None = None
    tools: list[str] | None = None
    env_vars: dict[str, str] | None = None
    name: str | None = None


@router.post("/sessions")
async def create_session(body: CreateSessionReq) -> dict:
    async with db_session() as db:
        acc = await crud.get_account(db, body.account_id)
        if acc is None:
            raise HTTPException(status_code=404, detail="账号不存在")
        worker_url = body.worker_url or acc.default_worker_url
        key = _gen_key()
        _session = await crud.create_session(
            db,
            key=key,
            account_id=body.account_id,
            worker_url=worker_url,
            model_config=body.model_settings,
            name=body.name,
        )
        # cascade account env_vars → session
        await cascade_account_env_to_session(key, body.account_id)
        # 覆盖 body 中的 session env_vars
        if body.env_vars:
            for k, v in body.env_vars.items():
                await crud.set_session_env(db, key, k, v)
        # 设置 session 工具集
        if body.tools is not None:
            await crud.set_session_tools(db, key, body.tools)
        # 设置 system prompt
        if body.system_prompt:
            await crud.add_system_prompt(db, key, body.system_prompt, priority=0)
    return {
        "key": key,
        "account_id": body.account_id,
        "name": body.name,
        "worker_url": worker_url,
        "status": "idle",
    }


@router.get("/sessions")
async def list_sessions(account_id: int | None = None) -> dict:
    async with db_session() as db:
        if account_id is not None:
            rows = await crud.list_account_sessions(db, account_id)
        else:
            from een.sdk.db.models import SessionRow
            from sqlalchemy import select
            res = await db.execute(
                select(SessionRow).where(SessionRow.is_deleted == False)  # noqa: E712
            )
            rows = list(res.scalars().all())
    return {
        "sessions": [
            {
                "key": r.key,
                "account_id": r.account_id,
                "name": r.name,
                "status": r.status,
                "worker_url": r.worker_url,
                "cutoff_seq": r.cutoff_seq,
            }
            for r in rows
        ]
    }


@router.get("/sessions/{key}")
async def get_session(key: str) -> dict:
    async with db_session() as db:
        s = await crud.get_session(db, key)
        if s is None:
            raise HTTPException(status_code=404, detail="session 不存在")
        env_vars = await crud.get_session_env_vars(db, key)
        tools = await crud.get_session_tools(db, key)
    return {
        "key": s.key,
        "account_id": s.account_id,
        "name": s.name,
        "status": s.status,
        "worker_url": s.worker_url,
        "model_config": (
            json.loads(s.model_config_json) if s.model_config_json else None
        ),
        "soul_md": s.soul_md or "",
        "cutoff_seq": s.cutoff_seq,
        "env_vars": env_vars,
        "tools": tools,
    }


@router.patch("/sessions/{key}/config")
async def update_session_config(key: str, body: UpdateSessionConfigReq) -> dict:
    async with db_session() as db:
        s = await crud.get_session(db, key)
        if s is None:
            raise HTTPException(status_code=404, detail="session 不存在")
        if body.worker_url is not None:
            await crud.update_session_config(
                db, key, worker_url=body.worker_url
            )
        if body.model_settings is not None:
            await crud.update_session_config(
                db, key, model_config=body.model_settings
            )
        if body.name is not None:
            await crud.update_session_config(db, key, name=body.name)
        if body.tools is not None:
            await crud.set_session_tools(db, key, body.tools)
        if body.env_vars:
            for k, v in body.env_vars.items():
                await crud.set_session_env(db, key, k, v)
    return {"ok": True}


@router.post("/sessions/{key}/fork")
async def fork_session(key: str) -> dict:
    """复制 session（含 env_vars / tools / system_prompts）。"""
    new_key = _gen_key()
    async with db_session() as db:
        s = await crud.get_session(db, key)
        if s is None:
            raise HTTPException(status_code=404, detail="session 不存在")
        _new_session = await crud.create_session(
            db,
            key=new_key,
            account_id=s.account_id,
            worker_url=s.worker_url,
            model_config=(
                json.loads(s.model_config_json) if s.model_config_json else None
            ),
            name=s.name,
        )
        # 复制 env_vars
        env_vars = await crud.get_session_env_vars(db, key)
        for k, v in env_vars.items():
            await crud.set_session_env(db, new_key, k, v)
        # 复制 tools
        tools = await crud.get_session_tools(db, key)
        if tools:
            await crud.set_session_tools(db, new_key, tools)
        # 复制 system_prompts
        prompts = await crud.list_system_prompts(db, key)
        for p in prompts:
            await crud.add_system_prompt(db, new_key, p.content, p.priority)
        # 复制 soul.md
        if s.soul_md:
            await crud.update_soul(db, new_key, s.soul_md)
    return {"key": new_key, "forked_from": key}


@router.delete("/sessions/{key}")
async def delete_session(key: str) -> dict:
    async with db_session() as db:
        s = await crud.get_session(db, key)
        if s is None:
            raise HTTPException(status_code=404, detail="session 不存在")
        s.is_deleted = True
    return {"ok": True}


class AddSystemPromptReq(BaseModel):
    content: str
    priority: int = 0


@router.post("/sessions/{key}/system-prompts")
async def add_system_prompt(key: str, body: AddSystemPromptReq) -> dict:
    """为 session 追加一个 system prompt block（按 priority 排序拼接）。"""
    async with db_session() as db:
        s = await crud.get_session(db, key)
        if s is None:
            raise HTTPException(status_code=404, detail="session 不存在")
        row = await crud.add_system_prompt(db, key, body.content, body.priority)
    return {"ok": True, "id": row.id, "priority": body.priority}


@router.get("/sessions/{key}/system-prompts")
async def list_system_prompts(key: str) -> dict:
    """列出 session 当前的 system prompt blocks（按 priority 升序）。"""
    async with db_session() as db:
        blocks = await crud.list_system_prompts(db, key)
    return {
        "blocks": [
            {"id": b.id, "priority": b.priority, "content": b.content}
            for b in blocks
        ]
    }


class UpdateSoulReq(BaseModel):
    soul_md: str | None = None


@router.get("/sessions/{key}/soul")
async def get_soul(key: str) -> dict:
    """获取 session 的 soul.md 内容（角色/语气/人设）。"""
    async with db_session() as db:
        s = await crud.get_session(db, key)
        if s is None:
            raise HTTPException(status_code=404, detail="session 不存在")
    return {"soul_md": s.soul_md or ""}


@router.put("/sessions/{key}/soul")
async def update_soul(key: str, body: UpdateSoulReq) -> dict:
    """更新 session 的 soul.md 内容（角色/语气/人设）。"""
    async with db_session() as db:
        s = await crud.get_session(db, key)
        if s is None:
            raise HTTPException(status_code=404, detail="session 不存在")
        await crud.update_soul(db, key, body.soul_md)
    return {"ok": True}
