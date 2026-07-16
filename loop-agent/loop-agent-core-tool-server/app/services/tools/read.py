"""read 工具：读取文件内容（通过 Worker）。"""
from __future__ import annotations

from een.sdk.agents import ToolParams, ToolResult, resolve_session, session_key, tool

from ..worker_client import call_worker_fs_read


class ReadParams(ToolParams):
    path: str
    offset: int = 0
    limit: int = 2000


@tool(
    name="read",
    description="读取 Worker 文件系统中的文件内容。支持 offset/limit 行范围。",
    timeout_seconds=30,
)
async def read(params: ReadParams) -> ToolResult:
    sk = session_key()
    s = await resolve_session(sk)
    if s is None or not s.worker_url:
        return ToolResult(
            content=f"[read 失败] session {sk} 未配置 worker_url",
            is_error=True,
        )
    try:
        result = await call_worker_fs_read(
            params.path, s.worker_url,
            offset=params.offset, limit=params.limit,
        )
    except Exception as e:
        return ToolResult(
            content=f"[read '{params.path}' 失败] {e}",
            is_error=True,
        )
    content = result.get("content", "")
    header = (
        f"文件: {result.get('path', params.path)}\n"
        f"总行数: {result.get('total_lines', '?')}  "
        f"显示: offset={result.get('offset', 0)} limit={result.get('limit', 0)}\n"
        f"---\n"
    )
    return ToolResult(content=header + content)
