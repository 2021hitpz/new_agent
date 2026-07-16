"""LLMProvider 抽象基类 + 统一 StreamEvent 类型。"""
from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any, Literal


@dataclass
class StreamEvent:
    """统一的流式事件类型，屏蔽不同 provider 差异。"""

    type: Literal["text_delta", "thinking_delta", "tool_call", "done", "error"]
    content: str | None = None
    # tool_call 相关字段
    tool_call_id: str | None = None
    tool_name: str | None = None
    tool_arguments: str | None = None
    # error 相关
    error: str | None = None
    # 用量
    usage: dict[str, int] | None = None
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class LLMRequest:
    """统一请求结构。"""

    model: str
    messages: list[dict[str, Any]]
    tools: list[dict[str, Any]] | None = None
    system: str | None = None
    temperature: float = 0.7
    max_tokens: int | None = None


class LLMProvider(ABC):
    """LLM 供应商抽象基类。"""

    provider_name: str = "base"

    def __init__(
        self,
        api_key: str,
        base_url: str | None = None,
        *,
        auth_header: str | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self.api_key = api_key
        self.base_url = base_url
        # auth_header: 自定义认证 header 名（如 "api-key"），None 表示用 provider 默认行为
        self.auth_header = auth_header
        self.extra_headers = extra_headers or {}

    @abstractmethod
    async def stream(self, req: LLMRequest) -> AsyncIterator[StreamEvent]:
        """流式调用 LLM。yield StreamEvent 序列，最后以 StreamEvent(type='done') 结束。"""
        raise NotImplementedError
        yield  # pragma: no cover  # 让类型检查认为这是 async generator
