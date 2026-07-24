"""相似图聚类工具。"""
from __future__ import annotations

import json
from typing import Any

from een.sdk.agents import ToolParams, ToolResult, tool
from pydantic import Field

from .analyze import InlineImage, _resolve_images
from .image_ops import (
    analyze_image,
    average_hash,
    cluster_hashes,
    decode_data_uri,
    thumbnail,
)


class PhotographyClusterParams(ToolParams):
    image_ids: list[str] = Field(
        default_factory=list,
        description="会话内稳定图片 ID 列表",
    )
    images: list[InlineImage] = Field(
        default_factory=list,
        description="可选缩略图兜底",
    )
    threshold: int = Field(
        default=8,
        ge=0,
        le=32,
        description="aHash Hamming 距离阈值，越小越保守",
    )


@tool(
    name="photography.cluster",
    description=(
        "识别连拍/重复构图，输出相似簇与组内最佳（按清晰度）。"
        "多图选片时应先调用，确保首选与备选默认覆盖不同簇。"
    ),
    timeout_seconds=60,
    group="photography",
)
async def photography_cluster(params: PhotographyClusterParams) -> ToolResult:
    if not params.image_ids and not params.images:
        return ToolResult(content="请提供 image_ids 或 images", is_error=True)
    try:
        resolved = await _resolve_images(params.image_ids, params.images)
    except Exception as e:
        return ToolResult(content=f"读取图片失败: {e}", is_error=True)
    if not resolved:
        return ToolResult(content="未找到任何图片", is_error=True)

    items: list[tuple[str, int, float]] = []
    errors: list[str] = []
    for sid, data in resolved.items():
        try:
            img = thumbnail(decode_data_uri(data), 1024)
            h = average_hash(img)
            sharp = float(analyze_image(img)["sharpness"])
            items.append((sid, h, sharp))
        except Exception as e:
            errors.append(f"{sid}: {e}")

    if not items:
        return ToolResult(
            content="聚类失败: " + "; ".join(errors),
            is_error=True,
        )
    clusters = cluster_hashes(items, threshold=params.threshold)
    payload: dict[str, Any] = {
        "clusters": clusters,
        "threshold": params.threshold,
    }
    if errors:
        payload["partial_errors"] = errors
    return ToolResult(
        content="相似聚类结果：\n" + json.dumps(payload, ensure_ascii=False, indent=2)
    )
