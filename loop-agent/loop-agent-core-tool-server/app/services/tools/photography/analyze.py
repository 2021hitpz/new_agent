"""技术分析工具：清晰度 / 曝光 / 噪点。"""
from __future__ import annotations

import json
from typing import Any

from een.sdk.agents import ToolParams, ToolResult, session_key, tool
from een.sdk.db import crud
from een.sdk.db.engine import db_session
from pydantic import BaseModel, Field

from .image_ops import analyze_image, decode_data_uri, thumbnail


class InlineImage(BaseModel):
    id: str = Field(description="稳定图片 ID，如 img_a1b2c3d4")
    data: str = Field(description="data URI 或纯 base64（建议缩略图边长 ≤1024）")


class PhotographyAnalyzeParams(ToolParams):
    image_ids: list[str] = Field(
        default_factory=list,
        description="会话内稳定图片 ID 列表",
    )
    images: list[InlineImage] = Field(
        default_factory=list,
        description="可选：当服务端暂无法按 ID 读附件时传入缩略图兜底",
    )


async def _resolve_images(
    image_ids: list[str], images: list[InlineImage]
) -> dict[str, str]:
    """stable_id → data URI。"""
    found: dict[str, str] = {img.id: img.data for img in images}
    missing = [i for i in image_ids if i not in found]
    if not missing:
        return {k: found[k] for k in image_ids if k in found} if image_ids else found

    sk = session_key()
    async with db_session() as db:
        for sid in missing:
            att = await crud.get_session_attachment_by_stable_id(db, sk, sid)
            if att and att.get("data"):
                found[sid] = att["data"]
    if image_ids:
        return {k: found[k] for k in image_ids if k in found}
    return found


@tool(
    name="photography.analyze",
    description=(
        "对一组照片做确定性技术分析（清晰度、曝光、噪点估计）。"
        "选片前调用，把 flags 与数值作为专业质量分的客观输入；"
        "不要用本工具替代审美判断。失败时应降级为纯视觉选片并告知用户。"
    ),
    timeout_seconds=60,
    group="photography",
)
async def photography_analyze(params: PhotographyAnalyzeParams) -> ToolResult:
    if not params.image_ids and not params.images:
        return ToolResult(content="请提供 image_ids 或 images", is_error=True)
    try:
        resolved = await _resolve_images(params.image_ids, params.images)
    except Exception as e:
        return ToolResult(content=f"读取图片失败: {e}", is_error=True)
    if not resolved:
        return ToolResult(
            content="未找到任何图片。请确认稳定 ID，或通过 images 传入缩略图。",
            is_error=True,
        )

    results: list[dict[str, Any]] = []
    errors: list[str] = []
    for sid, data in resolved.items():
        try:
            img = thumbnail(decode_data_uri(data), 1024)
            metrics = analyze_image(img)
            metrics["image_id"] = sid
            results.append(metrics)
        except Exception as e:
            errors.append(f"{sid}: {e}")

    if not results:
        return ToolResult(
            content="技术分析全部失败: " + "; ".join(errors),
            is_error=True,
        )
    payload: dict[str, Any] = {"results": results}
    if errors:
        payload["partial_errors"] = errors
    return ToolResult(
        content="技术分析结果：\n" + json.dumps(payload, ensure_ascii=False, indent=2)
    )
