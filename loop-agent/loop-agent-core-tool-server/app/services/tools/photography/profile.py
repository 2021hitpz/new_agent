"""读取当前账号的结构化审美画像。"""
from __future__ import annotations

import json

from een.sdk.agents import ToolParams, ToolResult, require_account_id, tool
from een.sdk.db import crud
from een.sdk.db.engine import db_session
from pydantic import Field


class PhotographyProfileParams(ToolParams):
    scene: str | None = Field(
        default=None,
        description="可选：按场景过滤，如 portrait / street / global",
    )


@tool(
    name="photography.profile",
    description=(
        "读取当前用户跨会话积累的摄影审美画像，包括场景、喜欢和排斥的风格、"
        "偏好分数、置信度与最近证据。选片前如需核对画像可调用。"
    ),
    timeout_seconds=15,
    group="photography",
)
async def photography_profile(params: PhotographyProfileParams) -> ToolResult:
    account_id = await require_account_id()
    async with db_session() as db:
        rows = await crud.list_aesthetic_preferences(
            db, account_id, scene=params.scene
        )
    profile = [
        {
            "id": row.id,
            "scene": row.scene,
            "dimension": row.dimension,
            "value": row.value,
            "score": round(row.score, 3),
            "confidence": round(row.confidence, 3),
            "evidence_count": row.evidence_count,
            "last_reason": row.last_reason,
        }
        for row in rows
    ]
    if not profile:
        return ToolResult(content="当前还没有审美画像，需要通过选片反馈逐步学习。")
    return ToolResult(
        content="当前审美画像：\n"
        + json.dumps(profile, ensure_ascii=False, indent=2)
    )
