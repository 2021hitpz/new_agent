"""记录用户选片反馈，并更新跨会话审美画像。"""
from __future__ import annotations

import json
from typing import Literal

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

from .vocab import normalize_signals


class PreferenceSignal(BaseModel):
    dimension: str = Field(
        description="偏好维度 aspect，如 lighting、color、composition、emotion"
    )
    value: str = Field(
        description="该维度下单一、可复用的英文 snake_case 特征值（优先词表规范值）"
    )
    sentiment: float = Field(
        ge=-1,
        le=1,
        description="-1 强烈排斥，0 中性，1 强烈喜欢",
    )
    confidence: float = Field(
        ge=0,
        le=1,
        description="从用户表达中判断该信号的确定程度",
    )
    source: Literal["inferred", "explicit", "correction"] = Field(
        description=(
            "inferred=从选择弱推断；explicit=用户明确表达；"
            "correction=用户推翻或纠正既有偏好"
        )
    )
    reason: str = Field(description="支持该信号的用户原话或简短证据")
    scene: str | None = Field(
        default=None,
        description="场景：portrait/street/landscape/travel/food/other/global",
    )


class PairComparison(BaseModel):
    winner: str = Field(description="胜出稳定图片 ID")
    loser: str = Field(description="落选稳定图片 ID")
    user_reason: str = Field(default="", description="用户理由")


class PhotographyFeedbackParams(ToolParams):
    feedback_text: str = Field(description="用户本轮反馈的忠实摘要")
    signals: list[PreferenceSignal] = Field(
        min_length=1,
        description="从反馈中提取的原子偏好信号；不要凭空添加",
    )
    selected_images: list[str] = Field(
        default_factory=list,
        description="用户认可的稳定图片 ID，如 img_a1b2c3d4（兼容本批 image-N）",
    )
    rejected_images: list[str] = Field(
        default_factory=list,
        description="用户不认可的稳定图片 ID",
    )
    scene: str | None = Field(
        default=None,
        description="本轮场景；识别失败用 other",
    )
    pair_comparison: PairComparison | None = Field(
        default=None,
        description="可选 A/B 对比结果",
    )


@tool(
    name="photography.feedback",
    description=(
        "记录用户对选片结果的明确评价、纠正、A/B 选择，并更新跨会话审美画像。"
        "用户说喜欢/不喜欢、选择了某张、要求换选或指出判断错误时必须调用。"
        "仅从选择行为推测时用 inferred；用户明说时用 explicit；推翻旧判断时用 correction。"
        "图片引用优先使用稳定 ID（img_*）。"
    ),
    timeout_seconds=15,
    group="photography",
)
async def photography_feedback(params: PhotographyFeedbackParams) -> ToolResult:
    account_id = await require_account_id()
    signals = normalize_signals([signal.model_dump() for signal in params.signals])
    if params.scene:
        for s in signals:
            if not s.get("scene"):
                s["scene"] = params.scene
    context: dict = {
        "selected_images": params.selected_images,
        "rejected_images": params.rejected_images,
        "scene": params.scene,
    }
    if params.pair_comparison is not None:
        context["pair_comparison"] = params.pair_comparison.model_dump()
    async with db_session() as db:
        _, updated = await crud.record_photography_feedback(
            db,
            account_id=account_id,
            session_key=session_key(),
            feedback_text=params.feedback_text,
            signals=signals,
            selection_context=context,
        )
    snapshot = [
        {
            "id": row.id,
            "scene": row.scene,
            "dimension": row.dimension,
            "value": row.value,
            "score": round(row.score, 3),
            "confidence": round(row.confidence, 3),
        }
        for row in updated
    ]
    return ToolResult(
        content=(
            "已记录反馈并更新审美画像。发生变化的偏好：\n"
            + json.dumps(snapshot, ensure_ascii=False, indent=2)
        )
    )
