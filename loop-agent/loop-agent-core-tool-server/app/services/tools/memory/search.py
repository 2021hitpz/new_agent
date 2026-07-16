"""memory.search 工具：在所有 memory 中搜索内容。"""
from __future__ import annotations

from een.sdk.agents import ToolParams, ToolResult, resolve_session, session_key, tool

from ...worker_client import call_worker_exec


class MemorySearchParams(ToolParams):
    keyword: str


@tool(
    name="memory.search",
    description="在所有 memory 文件中搜索包含 keyword 的记忆。",
    timeout_seconds=15,
    group="memory",
)
async def memory_search(params: MemorySearchParams) -> ToolResult:
    sk = session_key()
    s = await resolve_session(sk)
    if s is None or not s.worker_url:
        return ToolResult(content="[memory.search 失败] 未配置 worker_url", is_error=True)
    safe_kw = params.keyword.replace("'", "'\\''")
    cmd = (
        f"mkdir -p .memory/{sk} && grep -rn -E '{safe_kw}' .memory/{sk}/ 2>/dev/null | head -50"
    )
    try:
        result = await call_worker_exec(cmd, s.worker_url, timeout=15)
    except Exception as e:
        return ToolResult(
            content=f"[memory.search 失败] {e}", is_error=True
        )
    stdout = result.get("stdout", "").strip()
    return ToolResult(
        content=f"匹配 '{params.keyword}' 的记忆条目：\n{stdout}"
        if stdout
        else f"未找到匹配 '{params.keyword}' 的记忆。"
    )
