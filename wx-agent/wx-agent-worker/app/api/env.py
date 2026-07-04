"""环境变量注入：PUT /api/env → 注入到后续子进程。"""
from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from ..config import config


router = APIRouter(prefix="/api")


class EnvReq(BaseModel):
    env: dict[str, str]


@router.put("/env")
async def set_env(body: EnvReq) -> dict:
    """合并到 injected_env（不替换）。"""
    config.injected_env.update(body.env)
    return {"ok": True, "current_keys": list(config.injected_env.keys())}


@router.get("/env")
async def get_env() -> dict:
    return {"env": dict(config.injected_env)}
