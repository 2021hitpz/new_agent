"""memory.read 工具：读取 session 的记忆文件。"""
from __future__ import annotations

import os

from een.sdk.agents import ToolParams, ToolResult, resolve_session, session_key, tool

from ...worker_client import call_worker_fs_read


class MemoryReadParams(ToolParams):
    name: str  # memory 名（如 "debug_log"）


@tool(
    name="memory.read",
    description=(
        "读取 session 的持久化记忆。"
        "记忆是带名字的文本片段，存储在 Worker 文件系统的 .memory/ 目录下。"
    ),
    timeout_seconds=15,
    group="memory",
)
async def memory_read(params: MemoryReadParams) -> ToolResult:
    sk = session_key()
    s = await resolve_session(sk)
    if s is None or not s.worker_url:
        return ToolResult(content="[memory.read 失败] 未配置 worker_url", is_error=True)
    # 安全化文件名
    safe_name = os.path.basename(params.name.replace(" ", "_"))
    path = f".memory/{sk}/{safe_name}.md"
    try:
        result = await call_worker_fs_read(path, s.worker_url, offset=0, limit=10000)
    except Exception as e:
        # 文件不存在等
        return ToolResult(
            content=f"[memory.read '{params.name}'] 记忆不存在或读取失败：{e}",
            is_error=True,
        )
    content = result.get("content", "")
    return ToolResult(
        content=f"记忆 '{params.name}' 内容：\n---\n{content}"
    )
