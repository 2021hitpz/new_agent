"""OpenAI 兼容 provider：调用 /v1/chat/completions SSE。"""
from __future__ import annotations

import json
from collections.abc import AsyncIterator

import httpx

from .base import LLMProvider, LLMRequest, StreamEvent
from .stream import parse_openai_sse_chunk


class OpenAIProvider(LLMProvider):
    provider_name = "openai"

    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.openai.com/v1",
        *,
        auth_header: str | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(api_key, base_url, auth_header=auth_header, extra_headers=extra_headers)

    async def stream(self, req: LLMRequest) -> AsyncIterator[StreamEvent]:
        url = f"{self.base_url}/chat/completions"
        # 把 system prompt（base + soul.md + blocks）作为第一条 system 消息注入
        messages = list(req.messages)
        if req.system:
            messages.insert(0, {"role": "system", "content": req.system})
        payload: dict = {
            "model": req.model,
            "messages": messages,
            "stream": True,
            "stream_options": {"include_usage": True},
            "temperature": req.temperature,
        }
        if req.tools:
            payload["tools"] = req.tools
        if req.max_tokens:
            payload["max_tokens"] = req.max_tokens
        # 认证 header：auth_header 优先，否则默认 Authorization: Bearer
        if self.auth_header:
            headers = {
                self.auth_header: self.api_key,
                "Content-Type": "application/json",
            }
        else:
            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            }
        # 合并额外 header
        if self.extra_headers:
            headers.update(self.extra_headers)
        tool_acc: dict[int, dict] = {}
        try:
            async with httpx.AsyncClient(timeout=300.0) as client:
                async with client.stream(
                    "POST", url, json=payload, headers=headers
                ) as resp:
                    if resp.status_code != 200:
                        text = await resp.aread()
                        yield StreamEvent(
                            type="error",
                            error=f"LLM HTTP {resp.status_code}: {text.decode('utf-8', errors='ignore')[:500]}",
                        )
                        return
                    async for line in resp.aiter_lines():
                        line = line.strip()
                        if not line or not line.startswith("data:"):
                            continue
                        data = line[len("data:") :].strip()
                        if data == "[DONE]":
                            yield StreamEvent(type="done")
                            return
                        try:
                            chunk = json.loads(data)
                        except json.JSONDecodeError:
                            continue
                        for ev in parse_openai_sse_chunk(chunk, tool_acc):
                            yield ev
        except httpx.HTTPError as e:
            yield StreamEvent(type="error", error=str(e))
