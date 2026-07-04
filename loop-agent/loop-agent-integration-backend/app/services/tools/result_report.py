"""result-report 工具：上报生成结果（图片/视频/文本）到企微聊天。"""
from __future__ import annotations

import logging

from een.sdk.agents import tool, ToolParams, ToolResult, session_key, resolve_env
from een.sdk.agents.state import state

logger = logging.getLogger(__name__)


class ReportParams(ToolParams):
    content: str
    media_type: str = "text"  # text / image / video
    media_url: str | None = None
    recipient: str | None = None


@tool(
    name="result-report",
    description=(
        "上报生成结果到企微聊天。支持 text/image/video 三种类型。"
        "需要在 session env_vars 中配置 QW_BOT_WEBHOOK（企微机器人 webhook）。"
    ),
    timeout_seconds=30,
    required_env=["QW_BOT_WEBHOOK"],
)
async def result_report(params: ReportParams) -> ToolResult:
    sk = session_key()
    env_vars = await resolve_env(sk)
    webhook = env_vars.get("QW_BOT_WEBHOOK")
    if not webhook:
        return ToolResult(
            content="[result-report 失败] 未配置 QW_BOT_WEBHOOK",
            is_error=True,
        )
    # 构造企微机器人消息
    if params.media_type == "text":
        payload = {
            "msgtype": "text",
            "text": {"content": params.content},
        }
    elif params.media_type == "image" and params.media_url:
        payload = {
            "msgtype": "image",
            "image": {"url": params.media_url},
        }
    elif params.media_type == "video" and params.media_url:
        payload = {
            "msgtype": "video",
            "video": {"url": params.media_url, "title": params.content[:50]},
        }
    else:
        payload = {
            "msgtype": "text",
            "text": {"content": params.content},
        }
    try:
        import httpx

        client = state.http_client or httpx.AsyncClient(timeout=30.0)
        resp = await client.post(webhook, json=payload, timeout=30.0)
        if resp.status_code != 200:
            return ToolResult(
                content=f"[result-report HTTP {resp.status_code}] {resp.text[:300]}",
                is_error=True,
            )
    except Exception as e:
        return ToolResult(
            content=f"[result-report 失败] {e}", is_error=True
        )
    return ToolResult(
        content=(
            f"已上报 {params.media_type} 结果到企微。\n"
            f"内容预览: {params.content[:100]}"
        )
    )
