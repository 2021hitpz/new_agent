"""process.stdin 工具：向后台进程发送 stdin。"""
from __future__ import annotations

from een.sdk.agents import ToolParams, ToolResult, resolve_session, session_key, tool

from ...worker_client import call_worker_process_stdin


class StdinParams(ToolParams):
    pid: str
    data: str


@tool(
    name="process.stdin",
    description="向 Worker 上的后台进程 stdin 发送数据。",
    timeout_seconds=15,
    group="process",
)
async def process_stdin(params: StdinParams) -> ToolResult:
    sk = session_key()
    s = await resolve_session(sk)
    if s is None or not s.worker_url:
        return ToolResult(content="[process.stdin 失败] 未配置 worker_url", is_error=True)
    try:
        result = await call_worker_process_stdin(
            params.pid, params.data, s.worker_url
        )
    except Exception as e:
        return ToolResult(
            content=f"[process.stdin '{params.pid}' 失败] {e}",
            is_error=True,
        )
    return ToolResult(
        content=f"已向进程 {params.pid} 发送 {result.get('bytes', 0)} 字节 stdin。"
    )
