"""spawn_normal_task / spawn_background_task — 两级异步工具执行。

- normal_task：执行完成后 POST /tool-result → decr 计数器 → 所有完成触发下一轮 LLM
- background_task：长任务（如 process.start），先返回初值给 LLM 继续运行，
  完成后 POST /sessions/{key}/notify 入队 pending，下一轮 LLM 看到结果

两者都通过 asyncio.create_task() fire-and-forget 启动。
"""
from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Awaitable, Callable
from typing import Any

import httpx

from ..db.crud import insert_background_task, update_background_task
from ..db.engine import db_session
from .context import get_request_context
from .models import ToolResult
from .state import state

logger = logging.getLogger(__name__)


def _http() -> httpx.AsyncClient:
    if state.http_client is None:
        state.http_client = httpx.AsyncClient(timeout=600.0)
    return state.http_client


async def _post_tool_result(
    session_key: str,
    call_id: str,
    run_id: str,
    content: str,
    is_error: bool = False,
    attachments: list[dict] | None = None,
) -> None:
    """回调 session-manager 的 /tool-result 端点。"""
    sm_url = state.session_manager_url.rstrip("/")
    url = f"{sm_url}/api/v1/sessions/{session_key}/tool-result"
    payload = {
        "call_id": call_id,
        "run_id": run_id,
        "session_key": session_key,
        "content": content,
        "is_error": is_error,
    }
    if attachments:
        payload["attachments"] = attachments
    try:
        resp = await _http().post(url, json=payload, timeout=30.0)
        if resp.status_code >= 400:
            logger.error(
                "POST /tool-result 失败 status=%s body=%s",
                resp.status_code,
                resp.text[:300],
            )
    except Exception as e:
        logger.exception("POST /tool-result 异常: %s", e)


async def _post_notify(
    session_key: str, content: str, source: str = "notify"
) -> None:
    """回调 session-manager 的 /notify 端点。"""
    sm_url = state.session_manager_url.rstrip("/")
    url = f"{sm_url}/api/v1/sessions/{session_key}/notify"
    payload = {"content": content, "source": source}
    try:
        resp = await _http().post(url, json=payload, timeout=30.0)
        if resp.status_code >= 400:
            logger.error(
                "POST /notify 失败 status=%s body=%s",
                resp.status_code,
                resp.text[:300],
            )
    except Exception as e:
        logger.exception("POST /notify 异常: %s", e)


def spawn_normal_task(
    coro: Awaitable[ToolResult],
    *,
    tool_name: str,
) -> None:
    """启动 normal task：执行完成后 POST /tool-result。

    coro 是调用方已经构造好的协程对象，内部应完成工具执行并返回 ToolResult。
    上下文（session_key/call_id/run_id）从 SessionRequestContext 读取。
    """
    ctx = get_request_context()

    async def _runner() -> None:
        try:
            result = await coro
            await _post_tool_result(
                ctx.session_key,
                ctx.call_id,
                ctx.run_id,
                result.content,
                result.is_error,
                result.attachments,
            )
        except Exception as e:
            logger.exception("normal task 执行失败 tool=%s: %s", tool_name, e)
            await _post_tool_result(
                ctx.session_key,
                ctx.call_id,
                ctx.run_id,
                f"[tool {tool_name} crashed] {e}",
                is_error=True,
            )

    asyncio.create_task(_runner())


def spawn_background_task(
    poll_coro_factory: Callable[[BackgroundHandle], Awaitable[ToolResult | None]],
    *,
    tool_name: str,
    timeout: float = 420.0,
) -> str:
    """启动 background task：长任务后台跑，完成后通过 /notify 通知。

    poll_coro_factory 接收 BackgroundHandle，返回 None 表示仍在进行中，
    返回 ToolResult 表示最终完成。

    完成后：
    1. 更新 background_tasks 表
    2. POST /sessions/{key}/notify 入队 pending（下一轮 LLM 看到结果）

    注意：调用此函数的工具本身（normal_task）应返回一个"任务已启动"的
    ToolResult 给 LLM（通过 spawn_normal_task 的 tool-result 路径）。
    spawn_background_task 不会发送 initial_result，避免双发。

    返回 task_id（用于追踪）。
    """
    ctx = get_request_context()
    task_id = uuid.uuid4().hex

    # 先持久化 background task 记录
    async def _init_bg() -> None:
        async with db_session() as db:
            await insert_background_task(
                db, ctx.session_key, task_id, tool_name
            )

    # 启动 task
    async def _bg_runner() -> None:
        await _init_bg()
        handle = BackgroundHandle(task_id=task_id, timeout=timeout)
        final: ToolResult | None = None
        try:
            final = await asyncio.wait_for(
                poll_coro_factory(handle), timeout=timeout
            )
            status = "completed"
        except TimeoutError:
            status = "failed"
            final = ToolResult(
                content=f"[background task {tool_name} 超时({timeout}s)]",
                is_error=True,
            )
        except Exception as e:
            logger.exception("background task 异常 tool=%s: %s", tool_name, e)
            status = "failed"
            final = ToolResult(
                content=f"[background task {tool_name} 异常: {e}]",
                is_error=True,
            )
        # 更新 DB
        result_dict: dict[str, Any] | None = None
        if final is not None:
            result_dict = {
                "content": final.content,
                "is_error": final.is_error,
            }
        try:
            async with db_session() as db:
                await update_background_task(db, task_id, status, result_dict)
        except Exception as e:
            logger.exception("update background task 失败: %s", e)
        # 通过 notify 通知 session-manager
        if final is not None:
            await _post_notify(
                ctx.session_key,
                final.content,
                source="notify",
            )

    asyncio.create_task(_bg_runner())
    return task_id


class BackgroundHandle:
    """后台任务执行时的句柄，提供给 poll_coro_factory 使用。"""

    def __init__(self, *, task_id: str, timeout: float) -> None:
        self.task_id = task_id
        self.timeout = timeout
        self._cancelled = False

    def is_cancelled(self) -> bool:
        return self._cancelled

    def cancel(self) -> None:
        self._cancelled = True
