"""chat 端点：/send, /tool-result, /notify。"""
from __future__ import annotations

import logging

from een.sdk.db import crud
from een.sdk.db.engine import db_session
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..services.image_ids import normalize_attachments
from ..services.pending import enqueue_pending
from ..services.runner import _handle_tool_result, launch_llm_round

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1")


class ImageContent(BaseModel):
    type: str = "image"  # 预留，目前仅 image
    id: str | None = None
    name: str | None = None
    data: str  # data URI: "data:image/png;base64,..."
    mime_type: str | None = None


class SendReq(BaseModel):
    content: str
    # 可选：允许 caller 自带 source（默认 send）
    source: str = "send"
    # 图片附件（data URI），随消息直传存 DB，LLM 以多模态 content 看图
    images: list[ImageContent] = []


class ToolResultReq(BaseModel):
    call_id: str
    run_id: str
    session_key: str | None = None
    content: str
    is_error: bool = False
    # 图片附件（复用 ImageContent 结构）
    attachments: list[ImageContent] | None = None


class NotifyReq(BaseModel):
    content: str
    source: str = "notify"


@router.post("/sessions/{key}/send")
async def send_message(key: str, body: SendReq) -> dict:
    """用户发送消息 → 入队 pending → launch_llm_round。"""
    # 验证 session 存在
    async with db_session() as db:
        s = await crud.get_session(db, key)
        if s is None:
            raise HTTPException(status_code=404, detail="session 不存在")
    # images → attachments dict 列表，随 pending 携带；规范化稳定 ID
    attachments = (
        normalize_attachments([img.model_dump() for img in body.images])
        if body.images
        else None
    )
    await enqueue_pending(key, body.source, body.content, attachments=attachments)
    launched = await launch_llm_round(key, stop_if_no_pending=True)
    return {
        "ok": True,
        "session_key": key,
        "launched": launched,
        "status": "running" if launched else "queued",
    }


@router.post("/sessions/{key}/tool-result")
async def tool_result(key: str, body: ToolResultReq) -> dict:
    """工具回调：写消息 + DECR counter + 触发下一轮。"""
    # 验证 session 存在
    async with db_session() as db:
        s = await crud.get_session(db, key)
        if s is None:
            raise HTTPException(status_code=404, detail="session 不存在")
    attachments = (
        normalize_attachments([img.model_dump() for img in body.attachments])
        if body.attachments
        else None
    )
    await _handle_tool_result(
        session_key=key,
        call_id=body.call_id,
        run_id=body.run_id,
        content=body.content,
        is_error=body.is_error,
        attachments=attachments,
    )
    return {"ok": True}


@router.post("/sessions/{key}/notify")
async def notify(key: str, body: NotifyReq) -> dict:
    """后台任务完成 → 入队 pending → launch_llm_round。"""
    async with db_session() as db:
        s = await crud.get_session(db, key)
        if s is None:
            raise HTTPException(status_code=404, detail="session 不存在")
    await enqueue_pending(key, body.source, body.content)
    launched = await launch_llm_round(key, stop_if_no_pending=True)
    return {"ok": True, "launched": launched}
