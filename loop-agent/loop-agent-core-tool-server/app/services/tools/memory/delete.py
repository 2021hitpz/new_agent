"""memory.delete 工具：删除记忆。"""
from __future__ import annotations

import os

from een.sdk.agents import ToolParams, ToolResult, resolve_session, session_key, tool

from ...worker_client import call_worker_fs_delete


class MemoryDeleteParams(ToolParams):
    name: str


@tool(
    name="memory.delete",
    description="删除指定名字的记忆。",
    timeout_seconds=15,
    group="memory",
)
async def memory_delete(params: MemoryDeleteParams) -> ToolResult:
    sk = session_key()
    s = await resolve_session(sk)
    if s is None or not s.worker_url:
        return ToolResult(content="[memory.delete 失败] 未配置 worker_url", is_error=True)
    safe_name = os.path.basename(params.name.replace(" ", "_"))
    path = f".memory/{sk}/{safe_name}.md"
    try:
        await call_worker_fs_delete(path, s.worker_url)
    except Exception as e:
        return ToolResult(
            content=f"[memory.delete '{params.name}' 失败] {e}",
            is_error=True,
        )
    return ToolResult(content=f"已删除记忆 '{params.name}'。")
