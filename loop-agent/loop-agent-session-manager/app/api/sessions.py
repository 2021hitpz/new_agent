"""Session 查询/管理端点。"""
from __future__ import annotations

import json

from een.sdk.db import crud
from een.sdk.db.engine import db_session
from fastapi import APIRouter, HTTPException

router = APIRouter(prefix="/api/v1")


@router.get("/sessions/{key}")
async def get_session(key: str) -> dict:
    async with db_session() as db:
        s = await crud.get_session(db, key)
        if s is None:
            raise HTTPException(status_code=404, detail="session 不存在")
    return {
        "key": s.key,
        "account_id": s.account_id,
        "status": s.status,
        "worker_url": s.worker_url,
        "model_config": (
            json.loads(s.model_config_json) if s.model_config_json else None
        ),
        "cutoff_seq": s.cutoff_seq,
    }


@router.get("/sessions/{key}/messages")
async def list_messages(key: str, limit: int = 100) -> dict:
    async with db_session() as db:
        s = await crud.get_session(db, key)
        if s is None:
            raise HTTPException(status_code=404, detail="session 不存在")
        from een.sdk.db.models import MessageRow
        from sqlalchemy import select
        res = await db.execute(
            select(MessageRow)
            .where(
                MessageRow.session_key == key,
                MessageRow.seq > s.cutoff_seq,
            )
            .order_by(MessageRow.seq)
            .limit(limit)
        )
        rows = list(res.scalars().all())
    return {
        "messages": [
            {
                "seq": r.seq,
                "role": r.role,
                "content": r.content,
                "tool_calls": (
                    json.loads(r.tool_calls_json) if r.tool_calls_json else None
                ),
                "tool_call_id": r.tool_call_id,
                "is_compaction": r.is_compaction,
                "attachments": (
                    json.loads(r.attachments_json) if r.attachments_json else None
                ),
            }
            for r in rows
        ]
    }


@router.get("/sessions/{key}/pending")
async def list_pending(key: str) -> dict:
    """查看当前 pending 队列。"""
    from een.sdk.db.models import PendingMessageRow
    from sqlalchemy import select
    async with db_session() as db:
        res = await db.execute(
            select(PendingMessageRow).where(
                PendingMessageRow.session_key == key,
                PendingMessageRow.status == "pending",  # noqa: E712
            )
        )
        rows = list(res.scalars().all())
    return {
        "pending": [
            {
                "id": r.id,
                "source": r.source,
                "content": r.content[:200],
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }


@router.post("/sessions/{key}/reset-circuit")
async def reset_session_circuit(key: str) -> dict:
    """重置 session 的熔断器。

    切换模型后调用，让新 provider 立即生效（无需等 30s 半开）。
    """
    from een.sdk.harness.resilience import reset_circuit

    reset_circuit(key)
    return {"ok": True}


@router.get("/sessions/{key}/traces")
async def list_traces(key: str, limit: int = 100) -> dict:
    """列出 session 的所有 trace（用于 eval 和 replay）。"""
    async with db_session() as db:
        s = await crud.get_session(db, key)
        if s is None:
            raise HTTPException(status_code=404, detail="session 不存在")
        rows = await crud.list_traces_by_session(db, key, limit=limit)
    return {
        "traces": [
            {
                "id": r.id,
                "run_id": r.run_id,
                "round_index": r.round_index,
                "request": (
                    json.loads(r.request_json) if r.request_json else None
                ),
                "response_events": (
                    json.loads(r.response_events_json)
                    if r.response_events_json
                    else None
                ),
                "tool_calls": (
                    json.loads(r.tool_calls_json) if r.tool_calls_json else None
                ),
                "tool_results": (
                    json.loads(r.tool_results_json)
                    if r.tool_results_json
                    else None
                ),
                "error": r.error,
                "duration_ms": r.duration_ms,
                "usage": (
                    json.loads(r.usage_json) if r.usage_json else None
                ),
                "llm_config": (
                    json.loads(r.llm_config_json)
                    if r.llm_config_json
                    else None
                ),
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }
