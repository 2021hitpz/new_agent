"""Skill 安装到 Worker：把 SKILL.md 内容写入 Worker 文件系统 .skills/ 目录。"""
from __future__ import annotations

import logging
import os

import httpx

from een.sdk.db.engine import db_session
from een.sdk.db import crud
from een.sdk.agents.state import state

logger = logging.getLogger(__name__)


async def install_skill_to_session(
    session_key: str, skill_name: str, content: str
) -> dict:
    """把 skill 内容写入 Worker 的 .skills/{name}.md。"""
    async with db_session() as db:
        s = await crud.get_session(db, session_key)
    if s is None or not s.worker_url:
        return {
            "ok": False,
            "error": f"session {session_key} 未配置 worker_url",
        }
    safe_name = os.path.basename(skill_name.replace(" ", "_"))
    path = f".skills/{safe_name}.md"
    url = s.worker_url.rstrip("/") + "/fs/write"
    payload = {"path": path, "content": content}
    try:
        client = state.http_client or httpx.AsyncClient(timeout=30.0)
        resp = await client.post(url, json=payload, timeout=30.0)
        if resp.status_code >= 400:
            return {
                "ok": False,
                "error": f"HTTP {resp.status_code}: {resp.text[:200]}",
            }
    except Exception as e:
        return {"ok": False, "error": str(e)}
    return {
        "ok": True,
        "installed_path": path,
        "worker_url": s.worker_url,
    }
