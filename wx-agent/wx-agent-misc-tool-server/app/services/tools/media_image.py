"""media.image 工具：调用 AI Service 生成图片。"""
from __future__ import annotations

import os

import httpx

from een.sdk.agents import tool, ToolParams, ToolResult, session_key, resolve_env
from een.sdk.agents.state import state


class ImageParams(ToolParams):
    prompt: str
    size: str = "1024x1024"
    model: str = "dall-e-3"


@tool(
    name="media.image",
    description=(
        "调用 AI 图片生成服务（OpenAI DALL-E 或兼容 API）生成图片。"
        "需要在 session env_vars 中配置 IMAGE_API_KEY。"
    ),
    timeout_seconds=120,
    required_env=["IMAGE_API_KEY"],
)
async def media_image(params: ImageParams) -> ToolResult:
    sk = session_key()
    env_vars = await resolve_env(sk)
    api_key = env_vars.get("IMAGE_API_KEY") or os.environ.get("IMAGE_API_KEY", "")
    if not api_key:
        return ToolResult(
            content="[media.image 失败] 未配置 IMAGE_API_KEY",
            is_error=True,
        )
    base_url = env_vars.get(
        "IMAGE_BASE_URL", "https://api.openai.com/v1"
    )
    url = f"{base_url.rstrip('/')}/images/generations"
    payload = {
        "model": params.model,
        "prompt": params.prompt,
        "n": 1,
        "size": params.size,
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    try:
        client = state.http_client or httpx.AsyncClient(timeout=180.0)
        resp = await client.post(url, json=payload, headers=headers, timeout=180.0)
        if resp.status_code != 200:
            return ToolResult(
                content=f"[media.image HTTP {resp.status_code}] {resp.text[:500]}",
                is_error=True,
            )
        data = resp.json()
    except Exception as e:
        return ToolResult(
            content=f"[media.image 失败] {e}", is_error=True
        )
    images = data.get("data", [])
    if not images:
        return ToolResult(content="[media.image] 未返回图片")
    url_or_b64 = images[0].get("url") or images[0].get("b64_json", "")
    return ToolResult(
        content=(
            f"图片生成成功。\n"
            f"prompt='{params.prompt}'\n"
            f"model={params.model} size={params.size}\n"
            f"image: {url_or_b64[:200]}{'...' if len(url_or_b64) > 200 else ''}"
        )
    )
