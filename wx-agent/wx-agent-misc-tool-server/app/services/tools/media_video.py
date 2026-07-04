"""media.video 工具：调用 AI 视频生成服务。"""
from __future__ import annotations

import asyncio
import os

import httpx

from een.sdk.agents import tool, ToolParams, ToolResult, session_key, resolve_env
from een.sdk.agents.state import state


class VideoParams(ToolParams):
    prompt: str
    duration: int = 5
    model: str = "text-to-video"


@tool(
    name="media.video",
    description=(
        "调用 AI 视频生成服务。"
        "需要在 session env_vars 中配置 VIDEO_API_KEY 和 VIDEO_BASE_URL。"
    ),
    timeout_seconds=300,
    required_env=["VIDEO_API_KEY"],
)
async def media_video(params: VideoParams) -> ToolResult:
    sk = session_key()
    env_vars = await resolve_env(sk)
    api_key = env_vars.get("VIDEO_API_KEY") or os.environ.get("VIDEO_API_KEY", "")
    if not api_key:
        return ToolResult(
            content="[media.video 失败] 未配置 VIDEO_API_KEY",
            is_error=True,
        )
    base_url = env_vars.get(
        "VIDEO_BASE_URL", "https://api.openai.com/v1"
    )
    url = f"{base_url.rstrip('/')}/videos/generations"
    payload = {
        "model": params.model,
        "prompt": params.prompt,
        "duration": params.duration,
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    try:
        client = state.http_client or httpx.AsyncClient(timeout=300.0)
        resp = await client.post(url, json=payload, headers=headers, timeout=300.0)
        if resp.status_code != 200:
            return ToolResult(
                content=f"[media.video HTTP {resp.status_code}] {resp.text[:500]}",
                is_error=True,
            )
        data = resp.json()
    except Exception as e:
        return ToolResult(
            content=f"[media.video 失败] {e}", is_error=True
        )
    video_url = data.get("url") or data.get("video_url", "")
    return ToolResult(
        content=(
            f"视频生成成功。\n"
            f"prompt='{params.prompt}'\n"
            f"duration={params.duration}s\n"
            f"video: {video_url[:200]}"
        )
    )
