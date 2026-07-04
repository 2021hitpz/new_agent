"""Tool Server 注册管理：拉取 manifest + UPSERT tool_registry。"""
from __future__ import annotations

import logging
from typing import Any

import httpx

from een.sdk.db.engine import db_session
from een.sdk.db import crud

logger = logging.getLogger(__name__)


async def fetch_manifest(server_url: str, timeout: float = 10.0) -> dict[str, Any]:
    """GET {server_url}/tools/manifest。"""
    url = server_url.rstrip("/") + "/tools/manifest"
    async with httpx.AsyncClient(timeout=timeout) as c:
        resp = await c.get(url)
        resp.raise_for_status()
        return resp.json()


async def upsert_tools_from_manifest(
    server_url: str,
    manifest: dict[str, Any],
) -> dict[str, Any]:
    """把 manifest 中的 tools/groups UPSERT 到 tool_registry。

    返回：
      {
        "tool_server": "...",
        "registered_tools": ["read", "write", ...],
        "registered_groups": ["memory", "process"],
        "conflicts": [{"tool_name": "...", "old_server": "..."}],
      }
    """
    server_url = server_url.rstrip("/")
    tools = manifest.get("tools", []) or []
    groups_meta = manifest.get("groups", []) or []
    groups_children: dict[str, list[str]] = {
        g["name"]: g.get("children", []) for g in groups_meta
    }
    registered_tools: list[str] = []
    conflicts: list[dict[str, Any]] = []
    async with db_session() as db:
        for t in tools:
            name = t.get("name")
            if not name:
                continue
            # 检查冲突
            existing = await crud.get_tool_registry(db, name)
            if (
                existing is not None
                and existing.server_url != server_url
                and not existing.server_url.startswith(server_url)
            ):
                conflicts.append(
                    {
                        "tool_name": name,
                        "old_server": existing.server_url,
                        "new_server": server_url,
                    }
                )
            await crud.upsert_tool_registry(
                db,
                tool_name=name,
                server_url=server_url,
                description=t.get("description"),
                parameters=t.get("parameters", {"type": "object"}),
                tool_type=t.get("tool_type", "tool"),
                group_key=t.get("group_key"),
                required_env=t.get("required_env", []),
                optional_env=t.get("optional_env", []),
            )
            registered_tools.append(name)
        # 显式注册 group（如果 manifest 没有把 group 作为 tool 暴露）
        existing_names = {t.get("name") for t in tools}
        for gname in groups_children.keys():
            if gname in existing_names:
                continue
            await crud.upsert_tool_registry(
                db,
                tool_name=gname,
                server_url=server_url,
                description=f"Tool Group: {gname}",
                parameters={
                    "type": "object",
                    "properties": {
                        "command": {
                            "type": "string",
                            "enum": ["expand", "collapse"],
                            "description": "展开或折叠工具组",
                        }
                    },
                    "required": ["command"],
                },
                tool_type="group",
                group_key=gname,
            )
            registered_tools.append(gname)
    return {
        "server_url": server_url,
        "registered_tools": registered_tools,
        "registered_groups": list(groups_children.keys()),
        "conflicts": conflicts,
    }
