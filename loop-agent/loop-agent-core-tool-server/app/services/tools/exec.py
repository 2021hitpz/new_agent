"""exec 工具：在 Worker 中执行命令（同步等待）。"""
from __future__ import annotations

from een.sdk.agents import ToolParams, ToolResult, resolve_session, session_key, tool

from ..worker_client import call_worker_exec


class ExecParams(ToolParams):
    command: str
    cwd: str | None = None
    timeout: int = 120


@tool(
    name="exec",
    description="在 Worker 沙盒中同步执行 shell 命令，返回 stdout/stderr/exit_code。",
    timeout_seconds=180,
)
async def exec_cmd(params: ExecParams) -> ToolResult:
    sk = session_key()
    s = await resolve_session(sk)
    if s is None or not s.worker_url:
        return ToolResult(content="[exec 失败] 未配置 worker_url", is_error=True)
    try:
        result = await call_worker_exec(
            params.command,
            s.worker_url,
            cwd=params.cwd,
            timeout=params.timeout,
        )
    except Exception as e:
        return ToolResult(
            content=f"[exec '{params.command}' 失败] {e}",
            is_error=True,
        )
    exit_code = result.get("exit_code", -1)
    stdout = result.get("stdout", "")
    stderr = result.get("stderr", "")
    is_err = exit_code != 0
    out = (
        f"命令: {params.command}\n"
        f"退出码: {exit_code}{' (timeout)' if result.get('timeout') else ''}\n"
        f"--- stdout ---\n{stdout[:4000]}\n"
    )
    if stderr:
        out += f"--- stderr ---\n{stderr[:4000]}\n"
    return ToolResult(content=out, is_error=is_err)
