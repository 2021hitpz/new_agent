"""记录正式选片快照（双评分 / 聚类）。"""
from __future__ import annotations

import json
from typing import Any

from een.sdk.agents import (
    ToolParams,
    ToolResult,
    require_account_id,
    session_key,
    tool,
)
from een.sdk.db import crud
from een.sdk.db.engine import db_session
from pydantic import BaseModel, Field


class ScoreEntry(BaseModel):
    professional: float = Field(ge=0, le=10, description="专业质量分 0-10")
    personal: float = Field(ge=0, le=10, description="个人匹配分 0-10")


class PhotographySelectionParams(ToolParams):
    primary: str = Field(description="首选稳定图片 ID")
    alternates: list[str] = Field(default_factory=list, description="备选稳定 ID")
    scores: dict[str, ScoreEntry] = Field(
        default_factory=dict,
        description="各图双评分，key 为稳定 ID",
    )
    scene: str | None = Field(default=None, description="场景标签")
    clusters: dict[str, Any] | None = Field(
        default=None, description="可选聚类快照"
    )
    summary: str = Field(default="", description="选片结论摘要")


@tool(
    name="photography.selection",
    description=(
        "记录一次正式选片的结构化快照（首选、备选、双评分、可选聚类）。"
        "完成选片输出后可调用，便于回溯；不会改写审美画像。"
    ),
    timeout_seconds=15,
    group="photography",
)
async def photography_selection(params: PhotographySelectionParams) -> ToolResult:
    account_id = await require_account_id()
    scores_json = {k: v.model_dump() for k, v in params.scores.items()}
    context = {
        "selected_images": [params.primary],
        "rejected_images": [],
        "scene": params.scene,
        "scores_json": scores_json,
        "clusters_json": params.clusters,
        "alternates": params.alternates,
        "selection_summary": params.summary,
    }
    async with db_session() as db:
        await crud.record_photography_event(
            db,
            account_id=account_id,
            session_key=session_key(),
            feedback_text=params.summary or f"选片：首选 {params.primary}",
            selection_context=context,
            signals=[],
        )
    return ToolResult(
        content="已记录选片快照：\n"
        + json.dumps(
            {
                "primary": params.primary,
                "alternates": params.alternates,
                "scores": scores_json,
                "scene": params.scene,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
