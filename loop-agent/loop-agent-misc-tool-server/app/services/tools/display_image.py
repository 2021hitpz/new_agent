"""display_image 工具：在对话中展示 Worker 文件系统里的本地图片。

供 agent 主动调用，把 worker workspace 内的本地图片（如 tal-image-gen 生成的图片）
读出来并附在工具结果上，前端在 assistant 消息区域渲染。
"""
from __future__ import annotations

import httpx

from een.sdk.agents import tool, ToolParams, ToolResult, session_key, resolve_session
from een.sdk.agents.state import state


class DisplayImageParams(ToolParams):
    path: str  # worker workspace 内的相对路径，如 "orange_cat.png"


@tool(
    name="display_image",
    description=(
        "在对话中展示 Worker 文件系统里的本地图片（如生成的图片）。"
        "path 为 worker workspace 内的相对路径。"
    ),
    timeout_seconds=30,
)
async def display_image(params: DisplayImageParams) -> ToolResult:
    sk = session_key()
    s = await resolve_session(sk)
    if s is None or not s.worker_url:
        return ToolResult(
            content="[display_image 失败] session 未配置 worker_url",
            is_error=True,
        )
    base = s.worker_url.rstrip("/")
    url = f"{base}/fs/read-binary"
    try:
        client = state.http_client or httpx.AsyncClient(timeout=30.0)
        resp = await client.post(url, json={"path": params.path}, timeout=30.0)
        if resp.status_code != 200:
            return ToolResult(
                content=(
                    f"[display_image 失败] worker 返回 HTTP {resp.status_code}: "
                    f"{resp.text[:300]}"
                ),
                is_error=True,
            )
        data = resp.json()
    except Exception as e:
        return ToolResult(
            content=f"[display_image 失败] 调用 worker 异常: {e}",
            is_error=True,
        )
    b64 = data.get("data", "")
    mime_type = data.get("mime_type") or "application/octet-stream"
    if not b64:
        return ToolResult(content=f"[display_image] 文件为空: {params.path}")
    data_uri = f"data:{mime_type};base64,{b64}"
    return ToolResult(
        content=f"已展示图片 {params.path}",
        attachments=[{"type": "image", "data": data_uri, "mime_type": mime_type}],
    )
