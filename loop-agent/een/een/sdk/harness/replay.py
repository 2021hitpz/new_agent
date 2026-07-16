"""ReplayProvider —— 从 trace 数据回放 LLM 响应。

用于 eval/benchmark：录制一个 session 的 trace 后，用 ReplayProvider 回放
相同的 LLM 响应，确保 eval 结果可复现。
"""
from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import Any

from een.sdk.db import crud
from een.sdk.db.engine import db_session
from een.sdk.llm.base import LLMProvider, LLMRequest, StreamEvent


class ReplayProvider(LLMProvider):
    """从预录的事件序列回放 LLM 流式响应。

    每次 stream() 调用回放下一个序列（per-call 递增）。
    """

    provider_name = "replay"

    def __init__(
        self,
        event_sequences: list[list[dict[str, Any]]],
        api_key: str = "replay",
        base_url: str = "http://replay",
    ) -> None:
        super().__init__(api_key, base_url)
        self._event_sequences = event_sequences
        self._call_index = 0

    async def stream(self, req: LLMRequest) -> AsyncIterator[StreamEvent]:
        if self._call_index < len(self._event_sequences):
            events = self._event_sequences[self._call_index]
            self._call_index += 1
        else:
            # 回放序列用完，返回空 done
            events = [{"type": "done"}]
        for ev_dict in events:
            yield StreamEvent(
                type=ev_dict.get("type", "text_delta"),
                content=ev_dict.get("content"),
                tool_call_id=ev_dict.get("tool_call_id"),
                tool_name=ev_dict.get("tool_name"),
                tool_arguments=ev_dict.get("tool_arguments"),
                error=ev_dict.get("error"),
                usage=ev_dict.get("usage"),
            )


async def load_trace_for_replay(session_key: str) -> list[list[dict[str, Any]]]:
    """从 DB 加载 session 的所有 trace，返回每轮的响应事件序列。

    返回格式：[[round1_events], [round2_events], ...]
    每个事件是 dict：{"type": "text_delta", "content": "...", ...}
    """
    async with db_session() as db:
        traces = await crud.list_traces_by_session(db, session_key, limit=10000)
    sequences: list[list[dict[str, Any]]] = []
    for t in traces:
        if t.response_events_json:
            try:
                events = json.loads(t.response_events_json)
                sequences.append(events)
            except json.JSONDecodeError:
                sequences.append([{"type": "done"}])
        else:
            sequences.append([{"type": "done"}])
    return sequences
