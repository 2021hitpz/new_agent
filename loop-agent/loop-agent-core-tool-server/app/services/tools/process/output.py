"""process.output 工具：查询后台进程输出。"""
from __future__ import annotations

from een.sdk.agents import ToolParams, ToolResult, resolve_session, session_key, tool

from ...worker_client import call_worker_process_output


class OutputParams(ToolParams):
    pid: str
    source: str = "stdout"  # stdout / stderr
    tail: int = 200
    filter_str: str | None = None


@tool(
    name="process.output",
    description="查询 Worker 上后台进程的 stdout / stderr 输出。支持 tail 和 filter。",
    timeout_seconds=15,
    group="process",
)
async def process_output(params: OutputParams) -> ToolResult:
    sk = session_key()
    s = await resolve_session(sk)
    if s is None or not s.worker_url:
        return ToolResult(content="[process.output 失败] 未配置 worker_url", is_error=True)
    try:
        result = await call_worker_process_output(
            params.pid, s.worker_url,
            source=params.source,
            tail=params.tail,
            filter_str=params.filter_str,
        )
    except Exception as e:
        return ToolResult(
            content=f"[process.output '{params.pid}' 失败] {e}",
            is_error=True,
        )
    lines = result.get("lines", [])
    text = "".join(lines)
    finished = result.get("finished", False)
    exit_code = result.get("exit_code")
    header = (
        f"进程 {params.pid} {params.source} (tail={params.tail}):\n"
        f"finished={finished} exit_code={exit_code}\n---\n"
    )
    return ToolResult(content=header + text[-4000:])
