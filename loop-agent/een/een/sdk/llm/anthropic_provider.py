"""Anthropic Claude provider：调用 /v1/messages SSE。"""
from __future__ import annotations

import json
from collections.abc import AsyncIterator

import httpx

from .base import LLMProvider, LLMRequest, StreamEvent


class AnthropicProvider(LLMProvider):
    provider_name = "anthropic"

    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.anthropic.com",
        *,
        auth_header: str | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(api_key, base_url, auth_header=auth_header, extra_headers=extra_headers)

    async def stream(self, req: LLMRequest) -> AsyncIterator[StreamEvent]:
        url = f"{self.base_url}/v1/messages"
        # 把 messages 中的 tool / assistant tool_calls 转成 Anthropic 格式
        system, messages = _convert_to_anthropic(req)
        payload: dict = {
            "model": req.model,
            "messages": messages,
            "system": system,
            "max_tokens": req.max_tokens or 4096,
            "stream": True,
        }
        if req.tools:
            payload["tools"] = _convert_tools_to_anthropic(req.tools)
        # 认证 header：auth_header 优先，否则默认 x-api-key
        auth_key = self.auth_header or "x-api-key"
        headers = {
            auth_key: self.api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }
        # 合并额外 header
        if self.extra_headers:
            headers.update(self.extra_headers)
        # tool_call 累积
        tool_acc: dict[str, dict] = {}
        try:
            async with httpx.AsyncClient(timeout=300.0) as client:
                async with client.stream(
                    "POST", url, json=payload, headers=headers
                ) as resp:
                    if resp.status_code != 200:
                        text = await resp.aread()
                        yield StreamEvent(
                            type="error",
                            error=f"Anthropic HTTP {resp.status_code}: {text.decode('utf-8', errors='ignore')[:500]}",
                        )
                        return
                    async for line in resp.aiter_lines():
                        line = line.strip()
                        if not line or not line.startswith("data:"):
                            continue
                        data = line[len("data:") :].strip()
                        try:
                            chunk = json.loads(data)
                        except json.JSONDecodeError:
                            continue
                        for ev in _parse_anthropic_event(chunk, tool_acc):
                            if ev is not None:
                                yield ev
        except httpx.HTTPError as e:
            yield StreamEvent(type="error", error=str(e))


def _convert_tools_to_anthropic(tools: list[dict]) -> list[dict]:
    """OpenAI 风格 tools → Anthropic 风格 tools。"""
    out: list[dict] = []
    for t in tools:
        if t.get("type") == "function":
            fn = t.get("function", {})
            out.append(
                {
                    "name": fn.get("name"),
                    "description": fn.get("description", ""),
                    "input_schema": fn.get("parameters", {"type": "object"}),
                }
            )
        else:
            # 已经是 anthropic 风格
            out.append(t)
    return out


def _convert_to_anthropic(
    req: LLMRequest,
) -> tuple[str | None, list[dict]]:
    """把 OpenAI 风格 messages 转成 Anthropic messages。

    1. system 单独提取
    2. role='tool' → role='user' + tool_result block
    3. assistant tool_calls → content=[{type:'tool_use', ...}]
    """
    if req.system:
        system = req.system
    else:
        # messages[0] 可能是 system
        system = None
    messages: list[dict] = []
    for m in req.messages:
        role = m.get("role")
        if role == "system":
            system = system or ""
            system += "\n" + (m.get("content") or "")
            continue
        if role == "tool":
            messages.append(
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "tool_result",
                            "tool_use_id": m.get("tool_call_id"),
                            "content": m.get("content", ""),
                        }
                    ],
                }
            )
            continue
        if role == "assistant" and m.get("tool_calls"):
            content: list[dict] = []
            if m.get("content"):
                content.append({"type": "text", "text": m["content"]})
            for tc in m["tool_calls"]:
                fn = tc.get("function", {})
                try:
                    args = json.loads(fn.get("arguments") or "{}")
                except json.JSONDecodeError:
                    args = {}
                content.append(
                    {
                        "type": "tool_use",
                        "id": tc.get("id"),
                        "name": fn.get("name"),
                        "input": args,
                    }
                )
            messages.append({"role": "assistant", "content": content})
            continue
        messages.append(
            {"role": role, "content": m.get("content", "")}
        )
    return system, messages


def _parse_anthropic_event(
    chunk: dict, tool_acc: dict[str, dict]
) -> list[StreamEvent | None]:
    events: list[StreamEvent | None] = []
    et = chunk.get("type")
    if et == "content_block_start":
        block = chunk.get("content_block", {})
        if block.get("type") == "tool_use":
            tool_acc[block.get("id", "")] = {
                "id": block.get("id"),
                "name": block.get("name"),
                "arguments": "",
            }
    elif et == "content_block_delta":
        delta = chunk.get("delta", {})
        dtype = delta.get("type")
        if dtype == "text_delta":
            events.append(
                StreamEvent(type="text_delta", content=delta.get("text", ""))
            )
        elif dtype == "thinking_delta":
            events.append(
                StreamEvent(
                    type="thinking_delta", content=delta.get("thinking", "")
                )
            )
        elif dtype == "input_json_delta":
            # 累积 tool_use 参数
            _idx = chunk.get("index")
            # 找到最近的 tool_acc 项（简化：取最后一个）
            if tool_acc:
                last_id = list(tool_acc.keys())[-1]
                tool_acc[last_id]["arguments"] += delta.get(
                    "partial_json", ""
                )
    elif et == "content_block_stop":
        # 如果有累积的 tool_acc，flush 出来
        pass
    elif et == "message_stop":
        for tid, tc in tool_acc.items():
            if tc.get("name"):
                events.append(
                    StreamEvent(
                        type="tool_call",
                        tool_call_id=tc["id"] or tid,
                        tool_name=tc["name"],
                        tool_arguments=tc["arguments"] or "{}",
                    )
                )
        events.append(StreamEvent(type="done"))
    return events
