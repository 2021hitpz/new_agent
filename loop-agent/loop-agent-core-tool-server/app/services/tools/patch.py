"""patch 工具：编辑文件（先读后写）。"""
from __future__ import annotations

from een.sdk.agents import ToolParams, ToolResult, resolve_session, session_key, tool

from ..worker_client import call_worker_fs_read, call_worker_fs_write


class PatchParams(ToolParams):
    path: str
    old_text: str
    new_text: str
    replace_all: bool = False


@tool(
    name="patch",
    description="编辑 Worker 文件系统中的文件：把 old_text 替换为 new_text。",
    timeout_seconds=60,
)
async def patch(params: PatchParams) -> ToolResult:
    sk = session_key()
    s = await resolve_session(sk)
    if s is None or not s.worker_url:
        return ToolResult(
            content=f"[patch 失败] session {sk} 未配置 worker_url",
            is_error=True,
        )
    # 先读
    try:
        read_resp = await call_worker_fs_read(
            params.path, s.worker_url, offset=0, limit=100000
        )
    except Exception as e:
        return ToolResult(
            content=f"[patch '{params.path}' 读取失败] {e}",
            is_error=True,
        )
    content = read_resp.get("content", "")
    if params.old_text not in content:
        return ToolResult(
            content=f"[patch '{params.path}' 失败] 未找到要替换的文本。",
            is_error=True,
        )
    if params.replace_all:
        new_content = content.replace(params.old_text, params.new_text)
    else:
        new_content = content.replace(params.old_text, params.new_text, 1)
    # 再写
    try:
        await call_worker_fs_write(params.path, new_content, s.worker_url)
    except Exception as e:
        return ToolResult(
            content=f"[patch '{params.path}' 写回失败] {e}",
            is_error=True,
        )
    return ToolResult(
        content=f"已编辑文件 {params.path}，"
        f"{'全部替换' if params.replace_all else '首次替换'}完成。"
    )
