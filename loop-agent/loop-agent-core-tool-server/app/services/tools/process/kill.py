"""process.kill 工具：终止后台进程。"""
from __future__ import annotations

from een.sdk.agents import ToolParams, ToolResult, resolve_session, session_key, tool

from ...worker_client import call_worker_process_kill


class KillParams(ToolParams):
    pid: str
    force: bool = False


@tool(
    name="process.kill",
    description="终止 Worker 上由 process.start 启动的后台进程。",
    timeout_seconds=15,
    group="process",
)
async def process_kill(params: KillParams) -> ToolResult:
    sk = session_key()
    s = await resolve_session(sk)
    if s is None or not s.worker_url:
        return ToolResult(content="[process.kill 失败] 未配置 worker_url", is_error=True)
    try:
        result = await call_worker_process_kill(
            params.pid, s.worker_url, force=params.force
        )
    except Exception as e:
        return ToolResult(
            content=f"[process.kill '{params.pid}' 失败] {e}",
            is_error=True,
        )
    return ToolResult(
        content=f"进程 {params.pid} 终止请求已发送：{result}"
    )
