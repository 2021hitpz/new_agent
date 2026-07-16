"""write 工具：写入文件（通过 Worker）。"""
from __future__ import annotations

from een.sdk.agents import ToolParams, ToolResult, resolve_session, session_key, tool

from ..worker_client import call_worker_fs_write


class WriteParams(ToolParams):
    path: str
    content: str


@tool(
    name="write",
    description="向 Worker 文件系统写入文件。会覆盖已存在的文件。",
    timeout_seconds=60,
)
async def write(params: WriteParams) -> ToolResult:
    sk = session_key()
    s = await resolve_session(sk)
    if s is None or not s.worker_url:
        return ToolResult(
            content=f"[write 失败] session {sk} 未配置 worker_url",
            is_error=True,
        )
    try:
        result = await call_worker_fs_write(
            params.path, params.content, s.worker_url
        )
    except Exception as e:
        return ToolResult(
            content=f"[write '{params.path}' 失败] {e}",
            is_error=True,
        )
    return ToolResult(
        content=f"已写入文件 {result.get('path', params.path)}，"
        f"共 {result.get('bytes', 0)} 字节。"
    )
