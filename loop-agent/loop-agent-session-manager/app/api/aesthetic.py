"""账号级审美画像 REST（供 Console UI，不经 Tool Server）。"""
from __future__ import annotations

import json

from een.sdk.db import crud
from een.sdk.db.engine import db_session
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/v1")


class PreferencePatch(BaseModel):
    score: float | None = Field(default=None, ge=-1, le=1)
    value: str | None = None
    scene: str | None = None
    last_reason: str | None = None


def _pref_dict(row) -> dict:
    return {
        "id": row.id,
        "scene": row.scene,
        "dimension": row.dimension,
        "value": row.value,
        "score": round(row.score, 3),
        "confidence": round(row.confidence, 3),
        "evidence_count": row.evidence_count,
        "evidence_weight": round(row.evidence_weight, 3),
        "last_reason": row.last_reason,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


@router.get("/accounts/{account_id}/aesthetic-preferences")
async def list_preferences(account_id: int, scene: str | None = None) -> dict:
    async with db_session() as db:
        account = await crud.get_account(db, account_id)
        if account is None or account.is_deleted:
            raise HTTPException(status_code=404, detail="账号不存在")
        rows = await crud.list_aesthetic_preferences(db, account_id, scene=scene)
    return {"preferences": [_pref_dict(r) for r in rows]}


@router.patch("/accounts/{account_id}/aesthetic-preferences/{pref_id}")
async def patch_preference(
    account_id: int, pref_id: int, body: PreferencePatch
) -> dict:
    async with db_session() as db:
        row = await crud.update_aesthetic_preference(
            db,
            account_id,
            pref_id,
            score=body.score,
            value=body.value,
            scene=body.scene,
            last_reason=body.last_reason or "用户在画像面板手动纠正",
        )
        if row is None:
            raise HTTPException(status_code=404, detail="偏好不存在")
    return {"preference": _pref_dict(row)}


@router.delete("/accounts/{account_id}/aesthetic-preferences/{pref_id}")
async def delete_preference(account_id: int, pref_id: int) -> dict:
    async with db_session() as db:
        ok = await crud.delete_aesthetic_preference(db, account_id, pref_id)
        if not ok:
            raise HTTPException(status_code=404, detail="偏好不存在")
    return {"ok": True}


@router.delete("/accounts/{account_id}/aesthetic-preferences")
async def clear_preferences(account_id: int) -> dict:
    async with db_session() as db:
        account = await crud.get_account(db, account_id)
        if account is None or account.is_deleted:
            raise HTTPException(status_code=404, detail="账号不存在")
        n = await crud.clear_aesthetic_preferences(db, account_id)
    return {"ok": True, "deleted": n}


@router.get("/accounts/{account_id}/photography-feedback")
async def list_feedback(account_id: int, limit: int = 20) -> dict:
    async with db_session() as db:
        account = await crud.get_account(db, account_id)
        if account is None or account.is_deleted:
            raise HTTPException(status_code=404, detail="账号不存在")
        rows = await crud.list_photography_feedback(db, account_id, limit=limit)
    events = []
    for r in rows:
        ctx = None
        if r.selection_context_json:
            try:
                ctx = json.loads(r.selection_context_json)
            except json.JSONDecodeError:
                ctx = None
        try:
            signals = json.loads(r.signals_json)
        except json.JSONDecodeError:
            signals = []
        events.append(
            {
                "id": r.id,
                "session_key": r.session_key,
                "feedback_text": r.feedback_text,
                "selection_context": ctx,
                "signals": signals,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
        )
    return {"events": events}
