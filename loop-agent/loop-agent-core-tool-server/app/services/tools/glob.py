"""glob 工具：通过 Worker exec 执行 find 命令做文件匹配。"""
from __future__ import annotations

from een.sdk.agents import ToolParams, ToolResult, resolve_session, session_key, tool

from ..worker_client import call_worker_exec


class GlobParams(ToolParams):
    pattern: str
    path: str = "."


@tool(
    name="glob",
    description="按 glob 模式查找文件（find + name 匹配）。如 pattern='*.py'。",
    timeout_seconds=30,
)
async def glob(params: GlobParams) -> ToolResult:
    sk = session_key()
    s = await resolve_session(sk)
    if s is None or not s.worker_url:
        return ToolResult(content="[glob 失败] 未配置 worker_url", is_error=True)
    # 用 find 实现简单 glob
    safe_pattern = params.pattern.replace("'", "'\\''")
    cmd = (
        f"find {params.path} -type f -name '{safe_pattern}' 2>/dev/null | head -200"
    )
    try:
        result = await call_worker_exec(
            cmd, s.worker_url, timeout=30
        )
    except Exception as e:
        return ToolResult(content=f"[glob 失败] {e}", is_error=True)
    stdout = result.get("stdout", "").strip()
    return ToolResult(
        content=f"匹配 '{params.pattern}' 在 {params.path} 下：\n{stdout}"
        if stdout
        else f"未找到匹配 '{params.pattern}' 的文件。"
    )
