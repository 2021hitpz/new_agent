"""dispatch_tool: fire-and-forget 跨服务 HTTP 调用工具。"""
from __future__ import annotations

import logging
import uuid
from typing import Any

import httpx
from een.sdk.agents.state import state
from een.sdk.db import crud
from een.sdk.db.engine import db_session
from een.sdk.harness import ToolDispatchContext, fire_hooks
from een.sdk.redis_client.client import get_redis
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
)

logger = logging.getLogger(__name__)


async def dispatch_tool(
    session_key: str,
    run_id: str,
    tool_name: str,
    arguments: dict[str, Any],
    worker_url: str = "",
    tool_call_id: str = "",
) -> str:
    """分发工具调用：SET pending key → POST /tools/invoke（fire-and-forget）。

    返回 call_id（= LLM 的 tool_call id，用于 tool 消息的 tool_call_id，
    使前端能按 tool_call.id 匹配到 tool 结果）。
    """
    call_id = tool_call_id or uuid.uuid4().hex
    rc = get_redis()
    # 1. 从 DB 查工具的 server_url
    async with db_session() as db:
        tool = await crud.get_tool_registry(db, tool_name)
    if tool is None:
        logger.warning("工具未注册: %s", tool_name)
        # 立即回一个 error tool-result
        from .runner import _post_tool_result_inline  # 延迟导入避免循环
        await _post_tool_result_inline(
            session_key, call_id, run_id,
            f"[tool '{tool_name}' not registered]", is_error=True,
        )
        return call_id
    # 2. SET pending key（TTL 120s）
    await rc.set_pending(session_key, call_id, ttl=120)
    # 3. POST /tools/invoke（fire-and-forget）
    server_url = tool.server_url.rstrip("/")
    invoke_url = f"{server_url}/tools/invoke"
    payload = {
        "tool_name": tool_name,
        "arguments": arguments,
        "session_key": session_key,
        "worker_url": worker_url,
        "call_id": call_id,
        "run_id": run_id,
    }
    headers = {
        "X-Session-Key": session_key,
        "X-Worker-Url": worker_url,
        "X-Call-Id": call_id,
        "X-Run-Id": run_id,
    }

    # Hook: tool_dispatch（在 _fire 前触发，确保每个工具调用只 fire 一次）
    await fire_hooks(
        "tool_dispatch",
        ToolDispatchContext(
            session_key=session_key,
            run_id=run_id,
            tool_name=tool_name,
            arguments=arguments,
            call_id=call_id,
            server_url=server_url,
            payload=payload,
            headers=headers,
        ),
    )

    async def _fire() -> None:
        """带重试的 HTTP 工具调用。重试耗尽后入队死信。"""

        @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=30))
        async def _post_invoke() -> httpx.Response:
            client = state.http_client or httpx.AsyncClient(timeout=120.0)
            resp = await client.post(
                invoke_url, json=payload, headers=headers, timeout=120.0
            )
            if resp.status_code >= 400:
                raise RuntimeError(
                    f"invoke {tool_name} HTTP {resp.status_code}: {resp.text[:200]}"
                )
            return resp

        try:
            await _post_invoke()
        except Exception as e:
            logger.exception("dispatch_tool 重试耗尽 tool=%s: %s", tool_name, e)
            from .runner import _post_tool_result_inline

            await _post_tool_result_inline(
                session_key,
                call_id,
                run_id,
                f"[dispatch {tool_name} error after retries: {e}]",
                is_error=True,
            )
            # 入队死信
            try:
                async with db_session() as db:
                    await crud.enqueue_dead_letter(
                        db,
                        session_key=session_key,
                        tool_name=tool_name,
                        call_id=call_id,
                        error=str(e),
                    )
            except Exception:
                logger.exception("入队死信失败 tool=%s", tool_name)

    import asyncio

    asyncio.create_task(_fire())
    return call_id
