"""memory.write 工具：写入 session 的记忆文件。"""
from __future__ import annotations

import os

from een.sdk.agents import ToolParams, ToolResult, resolve_session, session_key, tool

from ...worker_client import call_worker_fs_write


class MemoryWriteParams(ToolParams):
    name: str
    content: str


@tool(
    name="memory.write",
    description=(
        "写入或覆盖 session 的持久化记忆。"
        "记忆是带名字的文本片段，用于跨轮次保留信息。"
    ),
    timeout_seconds=15,
    group="memory",
)
async def memory_write(params: MemoryWriteParams) -> ToolResult:
    sk = session_key()
    s = await resolve_session(sk)
    if s is None or not s.worker_url:
        return ToolResult(content="[memory.write 失败] 未配置 worker_url", is_error=True)
    safe_name = os.path.basename(params.name.replace(" ", "_"))
    path = f".memory/{sk}/{safe_name}.md"
    try:
        await call_worker_fs_write(path, params.content, s.worker_url)
    except Exception as e:
        return ToolResult(
            content=f"[memory.write '{params.name}' 失败] {e}",
            is_error=True,
        )
    return ToolResult(
        content=f"已写入记忆 '{params.name}'（{len(params.content)} 字节）。"
    )
