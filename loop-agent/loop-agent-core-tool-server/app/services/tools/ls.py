"""ls 工具：列出目录。"""
from __future__ import annotations

from een.sdk.agents import ToolParams, ToolResult, resolve_session, session_key, tool

from ..worker_client import call_worker_fs_list


class LsParams(ToolParams):
    path: str = "."


@tool(
    name="ls",
    description="列出 Worker 文件系统中指定路径下的目录内容。",
    timeout_seconds=30,
)
async def ls(params: LsParams) -> ToolResult:
    sk = session_key()
    s = await resolve_session(sk)
    if s is None or not s.worker_url:
        return ToolResult(content="[ls 失败] 未配置 worker_url", is_error=True)
    try:
        result = await call_worker_fs_list(params.path, s.worker_url)
    except Exception as e:
        return ToolResult(content=f"[ls '{params.path}' 失败] {e}", is_error=True)
    entries = result.get("entries", [])
    lines = []
    for e in entries:
        marker = "[DIR] " if e.get("is_dir") else "      "
        size = e.get("size", 0)
        lines.append(f"{marker}{e.get('name', '?'):40s} {size:>10} bytes")
    return ToolResult(
        content=f"目录 {params.path}:\n" + "\n".join(lines)
        if lines
        else f"目录 {params.path} 为空。"
    )
