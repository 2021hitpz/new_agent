"""Tool Server 注册 + manifest 拉取。"""
from __future__ import annotations

from een.sdk.db import crud
from een.sdk.db.engine import db_session
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..config import config
from ..services.tool_registry import (
    fetch_manifest,
    upsert_tools_from_manifest,
)

router = APIRouter(prefix="/api/v1")


class RegisterReq(BaseModel):
    url: str
    name: str | None = None


@router.post("/tool-servers/register")
async def register_tool_server(body: RegisterReq) -> dict:
    """注册工具服务器：拉取 manifest + UPSERT tool_registry。"""
    server_url = body.url.rstrip("/")
    name = body.name or server_url.split("//")[-1].split(":")[0].replace("/", "_")
    try:
        manifest = await fetch_manifest(server_url, timeout=config.manifest_timeout)
    except Exception as e:
        raise HTTPException(
            status_code=502,
            detail=f"无法从 {server_url}/tools/manifest 拉取清单: {e}",
        )
    async with db_session() as db:
        await crud.register_tool_server(db, name=name, url=server_url)
    result = await upsert_tools_from_manifest(server_url, manifest)
    return {
        "ok": True,
        "name": name,
        "url": server_url,
        "registered_tools": result["registered_tools"],
        "registered_groups": result["registered_groups"],
        "conflicts": result["conflicts"],
    }


@router.get("/tool-servers")
async def list_tool_servers() -> dict:
    async with db_session() as db:
        rows = await crud.list_tool_servers(db)
    return {
        "tool_servers": [
            {"id": r.id, "name": r.name, "url": r.url} for r in rows
        ]
    }


@router.get("/tool-registry")
async def list_tool_registry() -> dict:
    async with db_session() as db:
        rows = await crud.list_tool_registry(db)
    return {
        "tools": [
            {
                "tool_name": r.tool_name,
                "server_url": r.server_url,
                "description": r.description,
                "tool_type": r.tool_type,
                "group_key": r.group_key,
                "parameters": _loads(r.parameters_json),
                "required_env": _loads(r.required_env_json) or [],
                "optional_env": _loads(r.optional_env_json) or [],
            }
            for r in rows
        ]
    }


def _loads(s):
    import json

    return json.loads(s) if s else None
