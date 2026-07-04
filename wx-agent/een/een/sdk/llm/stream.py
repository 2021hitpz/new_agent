"""OpenAI 兼容流式响应解析（DeepSeek / 通义 / OpenAI 均可用）。"""
from __future__ import annotations

import json
from typing import Any

from .base import StreamEvent


def _accumulate_tool_calls(
    acc: dict[int, dict[str, Any]],
    tool_calls: list[dict[str, Any]] | None,
) -> None:
    """增量累积 tool_call 参数（OpenAI 风格）。"""
    if not tool_calls:
        return
    for tc in tool_calls:
        idx = tc.get("index", 0)
        if idx not in acc:
            acc[idx] = {
                "id": tc.get("id", ""),
                "name": "",
                "arguments": "",
            }
        if "id" in tc and tc["id"]:
            acc[idx]["id"] = tc["id"]
        fn = tc.get("function", {})
        if "name" in fn and fn["name"]:
            acc[idx]["name"] = fn["name"]
        if "arguments" in fn and fn["arguments"]:
            acc[idx]["arguments"] += fn["arguments"]


def parse_openai_sse_chunk(
    chunk: dict[str, Any],
    tool_call_acc: dict[int, dict[str, Any]],
) -> list[StreamEvent]:
    """解析一个 OpenAI SSE chunk，返回 0~N 个 StreamEvent。

    tool_call_acc 是调用方维护的累积字典（idx→{id,name,arguments}）。
    """
    events: list[StreamEvent] = []
    choices = chunk.get("choices") or []
    if not choices:
        return events
    choice = choices[0]
    delta = choice.get("delta", {}) or {}

    if delta.get("reasoning_content"):
        events.append(
            StreamEvent(type="thinking_delta", content=delta["reasoning_content"])
        )
    if delta.get("content"):
        events.append(StreamEvent(type="text_delta", content=delta["content"]))

    _accumulate_tool_calls(tool_call_acc, delta.get("tool_calls"))

    finish = choice.get("finish_reason")
    if finish:
        if tool_call_acc:
            for idx in sorted(tool_call_acc.keys()):
                tc = tool_call_acc[idx]
                if not tc["name"]:
                    continue
                events.append(
                    StreamEvent(
                        type="tool_call",
                        tool_call_id=tc["id"] or f"call_{idx}",
                        tool_name=tc["name"],
                        tool_arguments=tc["arguments"] or "{}",
                    )
                )
        usage = chunk.get("usage")
        if usage:
            events.append(StreamEvent(type="done", usage=usage))
        else:
            events.append(StreamEvent(type="done"))
    return events
