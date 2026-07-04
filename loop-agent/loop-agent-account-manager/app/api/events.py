"""SSE 事件订阅：从 Redis Stream events:{key} 续读 → 转发给客户端。

用 Redis Stream（XADD/XREAD）替代 Pub/Sub：
- 事件持久化，断线重连按 last_id 续读，不再丢失订阅前的事件
- XREAD BLOCK 超时发 keepalive，防代理超时断连
- 每条 SSE 带 id: <stream_id>，前端记录用于重连续读
"""
from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from een.sdk.db.engine import db_session
from een.sdk.db import crud
from een.sdk.redis_client.client import get_redis

router = APIRouter(prefix="/api/v1")


@router.get("/sessions/{key}/events")
async def session_events(key: str, request: Request) -> StreamingResponse:
    """SSE 端点。从 Redis Stream events:{key} 续读事件转发给客户端。

    断点续读：优先取 query param `last_id`，其次 `Last-Event-ID` header，
    默认 `$`（只读新事件）。首次连接发 hello；重连不发 hello，靠 Stream 续读补回。
    """
    # 验证 session 存在
    async with db_session() as db:
        s = await crud.get_session(db, key)
        if s is None:
            raise HTTPException(status_code=404, detail="session 不存在")

    rc = get_redis()
    last_id = (
        request.query_params.get("last_id")
        or request.headers.get("last-event-id")
        or "$"
    )
    is_first_connect = last_id == "$"

    async def event_stream():
        # 仅首次连接发 hello；重连靠 Stream 续读 + 前端 onopen 对齐
        if is_first_connect:
            yield f"event: hello\ndata: {json.dumps({'type': 'hello', 'session_key': key})}\n\n"
        try:
            async for msg_id, ev in rc.read_events(key, last_id):
                if ev is None:
                    # XREAD 超时 → keepalive，防代理 60s 超时断连
                    yield ": ping\n\n"
                    continue
                data = json.dumps(ev, ensure_ascii=False)
                yield f"id: {msg_id}\ndata: {data}\n\n"
        except asyncio.CancelledError:
            pass
        finally:
            pass

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
