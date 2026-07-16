"""Hook 上下文类型定义。

5 个埋点对应的 Context dataclass。所有 Context 都是可变的（LLMRequestContext
允许 hook 改写 request），其余 Context 仅供 hook 读取。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from een.sdk.llm.base import LLMRequest, StreamEvent


@dataclass
class RoundStartContext:
    """round_start 埋点：每轮 LLM 调用开始时触发（run_id 生成后）。"""

    session_key: str
    run_id: str
    round_index: int = 0
    started_at: int = 0


@dataclass
class LLMRequestContext:
    """llm_request 埋点：LLMRequest 构造后、provider.stream() 前。

    hook 可改写 request（如注入额外 system 消息、修改 temperature）。
    fire_hooks 返回的 ctx.request 会被 runner 使用。
    """

    session_key: str
    run_id: str
    request: LLMRequest
    llm_config: dict[str, Any] = field(default_factory=dict)


@dataclass
class LLMStreamEvent:
    """llm_stream 埋点：provider.stream() 循环内每个事件触发。"""

    session_key: str
    run_id: str
    event: StreamEvent


@dataclass
class ToolDispatchContext:
    """tool_dispatch 埋点：dispatch_tool 内 _fire() 调用前触发。

    在 executor.py 的 dispatch_tool 中 fire，确保每个工具调用只 fire 一次。
    """

    session_key: str
    run_id: str
    tool_name: str
    arguments: dict[str, Any] = field(default_factory=dict)
    call_id: str = ""
    server_url: str = ""
    payload: dict[str, Any] = field(default_factory=dict)
    headers: dict[str, str] = field(default_factory=dict)


@dataclass
class RoundEndContext:
    """round_end 埋点：_finish_or_drain 之前触发。

    包含本轮的完整结果（assistant_text + tool_calls + usage + duration）。
    """

    session_key: str
    run_id: str
    assistant_text: str = ""
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    error: str | None = None
    duration_ms: int = 0
    usage: dict[str, int] | None = None
    llm_config: dict[str, Any] = field(default_factory=dict)
