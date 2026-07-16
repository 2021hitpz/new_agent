"""grep 工具：内容搜索（通过 Worker exec 调用 grep）。"""
from __future__ import annotations

from een.sdk.agents import ToolParams, ToolResult, resolve_session, session_key, tool

from ..worker_client import call_worker_exec


class GrepParams(ToolParams):
    pattern: str
    path: str = "."
    include: str | None = None
    ignore_case: bool = False


@tool(
    name="grep",
    description="在 Worker 文件系统中按正则搜索文件内容。可指定 include 文件名过滤。",
    timeout_seconds=30,
)
async def grep(params: GrepParams) -> ToolResult:
    sk = session_key()
    s = await resolve_session(sk)
    if s is None or not s.worker_url:
        return ToolResult(content="[grep 失败] 未配置 worker_url", is_error=True)
    parts = ["grep", "-rn"]
    if params.ignore_case:
        parts.append("-i")
    # 转义 pattern
    safe_pat = params.pattern.replace("'", "'\\''")
    parts.append(f"-E '{safe_pat}'")
    if params.include:
        safe_inc = params.include.replace("'", "'\\''")
        parts.append(f"--include='{safe_inc}'")
    parts.append(params.path)
    parts.append("2>/dev/null | head -100")
    cmd = " ".join(parts)
    try:
        result = await call_worker_exec(cmd, s.worker_url, timeout=30)
    except Exception as e:
        return ToolResult(content=f"[grep 失败] {e}", is_error=True)
    stdout = result.get("stdout", "").strip()
    return ToolResult(
        content=f"匹配 '{params.pattern}' 的内容：\n{stdout}"
        if stdout
        else f"未找到匹配 '{params.pattern}' 的内容。"
    )
