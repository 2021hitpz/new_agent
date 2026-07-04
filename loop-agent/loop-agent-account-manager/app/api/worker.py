"""Worker 注册 + 容器创建（本地简化版只做注册）。"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from een.sdk.db.engine import db_session
from een.sdk.db import crud

router = APIRouter(prefix="/api/v1")


class RegisterWorkerReq(BaseModel):
    name: str
    worker_url: str
    type: str = "local"  # k8s / local / remote


class CreateContainerReq(BaseModel):
    name: str
    # 简化：仅返回一个虚拟 URL，实际 k8s 场景应调用 box_client.create_worker_box()
    image: str | None = None


@router.post("/worker/register")
async def register_worker(body: RegisterWorkerReq) -> dict:
    async with db_session() as db:
        row = await crud.register_worker(
            db, body.name, body.worker_url, body.type
        )
    return {
        "id": row.id,
        "name": row.name,
        "worker_url": row.worker_url,
        "type": row.type,
    }


@router.get("/workers")
async def list_workers() -> dict:
    async with db_session() as db:
        rows = await crud.list_workers(db)
    return {
        "workers": [
            {
                "id": r.id,
                "name": r.name,
                "worker_url": r.worker_url,
                "type": r.type,
            }
            for r in rows
        ]
    }


@router.post("/worker/container")
async def create_worker_container(body: CreateContainerReq) -> dict:
    """本地实现简化为：提示用户手动启动 worker 并注册。

    在生产环境中应调用 box_client.create_worker_box() 在 k8s 上启动 Pod。
    """
    raise HTTPException(
        status_code=501,
        detail=(
            "本地环境不支持自动创建容器。请手动启动 loop-agent-worker 服务后，"
            "调用 POST /api/v1/worker/register 注册。"
        ),
    )
