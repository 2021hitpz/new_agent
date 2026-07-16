"""process.start 工具：启动后台进程（spawn_background_task 模式）。

设计：
- normal_task 路径：调用 Worker 启动进程 → spawn_background_task 注册后台轮询 → 返回 "已启动" 给 LLM
- background_task 路径：每 3 秒轮询 Worker 进程状态，完成后通过 /notify 通知 session-manager
"""
from __future__ import annotations

import asyncio
import logging

from een.sdk.agents import (
    BackgroundHandle,
    ToolParams,
    ToolResult,
    resolve_session,
    session_key,
    spawn_background_task,
    tool,
)

from ...worker_client import (
    call_worker_process_output,
    call_worker_process_start,
)

logger = logging.getLogger(__name__)


class StartParams(ToolParams):
    command: str
    cwd: str | None = None


@tool(
    name="process.start",
    description=(
        "在 Worker 上启动后台进程（不等待完成）。"
        "立即返回 pid，进程完成后通过 notify 通知 session。"
    ),
    timeout_seconds=30,
    group="process",
)
async def process_start(params: StartParams) -> ToolResult:
    sk = session_key()
    s = await resolve_session(sk)
    if s is None or not s.worker_url:
        return ToolResult(
            content="[process.start 失败] 未配置 worker_url",
            is_error=True,
        )
    try:
        result = await call_worker_process_start(
            params.command, s.worker_url, cwd=params.cwd
        )
    except Exception as e:
        return ToolResult(
            content=f"[process.start 失败] {e}", is_error=True
        )
    pid = result.get("pid", "")
    os_pid = result.get("os_pid", "")

    # 启动 background task：每 3 秒轮询 Worker 进程状态
    async def _poll(handle: BackgroundHandle) -> ToolResult | None:
        worker_url = s.worker_url or ""
        while not handle.is_cancelled():
            await asyncio.sleep(3)
            try:
                output = await call_worker_process_output(
                    pid, worker_url, source="stdout", tail=500
                )
            except Exception as e:
                logger.exception("process.start 轮询失败: %s", e)
                return None
            if output.get("finished"):
                stdout_lines = output.get("lines", [])
                stdout = "".join(stdout_lines)
                exit_code = output.get("exit_code", -1)
                return ToolResult(
                    content=(
                        f"后台进程 '{params.command}' 已完成。\n"
                        f"pid={pid} os_pid={os_pid} exit_code={exit_code}\n"
                        f"--- stdout (tail) ---\n{stdout[-4000:]}"
                    ),
                    is_error=exit_code != 0,
                )
        return None

    spawn_background_task(_poll, tool_name="process.start", timeout=420.0)
    # normal_task 路径返回的"已启动"提示，会通过 /tool-result 发给 session-manager
    return ToolResult(
        content=(
            f"后台进程已启动。command='{params.command}' pid={pid} os_pid={os_pid}。\n"
            f"进程完成后会通过 notify 通知。可用 process.output 查询输出，"
            f"process.stdin 发送输入，process.kill 终止。"
        )
    )
