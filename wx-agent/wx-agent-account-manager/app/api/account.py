"""Account CRUD + env vars + cascade。"""
from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from een.sdk.db.engine import db_session, get_db
from een.sdk.db import crud
from ..services.cascade import cascade_env_to_sessions

router = APIRouter(prefix="/api/v1")


class CreateAccountReq(BaseModel):
    name: str
    default_worker_url: str | None = None
    default_model: str | None = None
    extra_config: dict[str, Any] | None = None
    env_vars: dict[str, str] | None = None


class UpdateConfigReq(BaseModel):
    default_worker_url: str | None = None
    default_model: str | None = None
    extra_config: dict[str, Any] | None = None
    env_vars: dict[str, str] | None = None


@router.post("/accounts")
async def create_account(body: CreateAccountReq) -> dict:
    async with db_session() as db:
        acc = await crud.create_account(
            db,
            body.name,
            body.default_worker_url,
            body.default_model,
            body.extra_config,
        )
        if body.env_vars:
            for k, v in body.env_vars.items():
                await crud.set_account_env(db, acc.id, k, v)
    return {
        "id": acc.id,
        "name": acc.name,
        "default_worker_url": acc.default_worker_url,
        "default_model": acc.default_model,
    }


@router.get("/accounts")
async def list_accounts() -> dict:
    async with db_session() as db:
        rows = await crud.list_accounts(db)
    return {
        "accounts": [
            {
                "id": r.id,
                "name": r.name,
                "default_worker_url": r.default_worker_url,
                "default_model": r.default_model,
            }
            for r in rows
        ]
    }


@router.get("/accounts/{account_id}")
async def get_account(account_id: int) -> dict:
    async with db_session() as db:
        acc = await crud.get_account(db, account_id)
        if acc is None:
            raise HTTPException(status_code=404, detail="账号不存在")
        env_vars = await crud.get_account_env_vars(db, account_id)
    return {
        "id": acc.id,
        "name": acc.name,
        "default_worker_url": acc.default_worker_url,
        "default_model": acc.default_model,
        "env_vars": env_vars,
        "extra_config": (
            json.loads(acc.extra_config_json) if acc.extra_config_json else None
        ),
    }


@router.patch("/accounts/{account_id}/config")
async def update_account_config(
    account_id: int, body: UpdateConfigReq, cascade: bool = False
) -> dict:
    async with db_session() as db:
        acc = await crud.get_account(db, account_id)
        if acc is None:
            raise HTTPException(status_code=404, detail="账号不存在")
        if body.default_worker_url is not None:
            acc.default_worker_url = body.default_worker_url
        if body.default_model is not None:
            acc.default_model = body.default_model
        if body.extra_config is not None:
            acc.extra_config_json = json.dumps(body.extra_config)
        if body.env_vars:
            for k, v in body.env_vars.items():
                await crud.set_account_env(db, account_id, k, v)
    if cascade and body.env_vars:
        n = await cascade_env_to_sessions(account_id, body.env_vars)
        return {"ok": True, "cascaded_sessions": n}
    return {"ok": True}


@router.get("/accounts/{account_id}/env-vars")
async def get_env_vars(account_id: int) -> dict:
    async with db_session() as db:
        env = await crud.get_account_env_vars(db, account_id)
    return {"account_id": account_id, "env_vars": env}


@router.put("/accounts/{account_id}/env-vars")
async def set_env_var(account_id: int, name: str, value: str) -> dict:
    async with db_session() as db:
        await crud.set_account_env(db, account_id, name, value)
    return {"ok": True}
