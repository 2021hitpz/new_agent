"""process.list 工具：列出 Worker 上所有进程。"""
from __future__ import annotations

from een.sdk.agents import ToolParams, ToolResult, resolve_session, session_key, tool

from ...worker_client import call_worker_process_list


class ListParams(ToolParams):
    pass


@tool(
    name="process.list",
    description="列出 Worker 上所有由 process.start 启动的进程及其状态。",
    timeout_seconds=15,
    group="process",
)
async def process_list(params: ListParams) -> ToolResult:
    sk = session_key()
    s = await resolve_session(sk)
    if s is None or not s.worker_url:
        return ToolResult(content="[process.list 失败] 未配置 worker_url", is_error=True)
    try:
        result = await call_worker_process_list(s.worker_url)
    except Exception as e:
        return ToolResult(
            content=f"[process.list 失败] {e}", is_error=True
        )
    procs = result.get("processes", [])
    if not procs:
        return ToolResult(content="当前没有运行中的进程。")
    lines = []
    for p in procs:
        status = "finished" if p.get("finished") else "running"
        lines.append(
            f"pid={p.get('pid'):12s} os_pid={p.get('os_pid'):8s} "
            f"status={status:8s} cmd='{p.get('command', '')}'"
        )
    return ToolResult(content="进程列表：\n" + "\n".join(lines))
