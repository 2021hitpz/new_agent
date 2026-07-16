"""Mock LLM Provider —— 用于测试，不实际调用 LLM API。

按预设脚本返回 SSE 事件序列，模拟 LLM 调用工具的场景。
支持 per-call 脚本：第 N 次调用返回第 N 个脚本（用于模拟多轮 Agent Loop）。
"""
from __future__ import annotations

from collections.abc import AsyncIterator

from .base import LLMProvider, LLMRequest, StreamEvent


class MockProvider(LLMProvider):
    """根据预设脚本返回流式事件。

    用法 1（代码内设置）：
        MockProvider.set_scripts([
            {"call": 1, "events": [
                {"type": "text_delta", "content": "让我看看..."},
                {"type": "tool_call", "tool_call_id": "c1",
                 "tool_name": "ls", "tool_arguments": '{"path": "."}'},
                {"type": "done"},
            ]},
            {"call": 2, "events": [
                {"type": "text_delta", "content": "以上是文件列表。"},
                {"type": "done"},
            ]},
            {"call": 0, "events": [  # 0 = 兜底（任何未匹配的 call 号）
                {"type": "text_delta", "content": "（mock 兜底）"},
                {"type": "done"},
            ]},
        ])

    用法 2（通过 llm_config.yaml 配置）：
        mock:
          provider: mock
          scripts:
            - call: 1
              events: [...]
            - call: 2
              events: [...]
    """

    provider_name = "mock"

    # 类级状态（跨实例共享，便于全局设置）
    _call_scripts: dict[int, list[dict]] = {}
    _fallback_script: list[dict] | None = None
    _call_count: int = 0
    _initialized: bool = False

    @classmethod
    def set_scripts(cls, scripts: list[dict]) -> None:
        """设置 per-call 脚本并重置计数器。"""
        cls._call_scripts = {}
        cls._fallback_script = None
        for s in scripts:
            call_num = s.get("call", 0)
            events = s.get("events", [])
            if call_num == 0:
                cls._fallback_script = events
            else:
                cls._call_scripts[call_num] = events
        cls._call_count = 0
        cls._initialized = True

    @classmethod
    def reset(cls) -> None:
        cls._call_scripts = {}
        cls._fallback_script = None
        cls._call_count = 0
        cls._initialized = False

    def __init__(
        self,
        api_key: str = "mock",
        base_url: str = "http://mock",
        *,
        scripts: list[dict] | None = None,
    ) -> None:
        super().__init__(api_key, base_url)
        # 首次创建时从配置初始化脚本（防止重复初始化重置计数器）
        if scripts and not MockProvider._initialized:
            MockProvider.set_scripts(scripts)

    async def stream(self, req: LLMRequest) -> AsyncIterator[StreamEvent]:
        MockProvider._call_count += 1
        # 选择脚本：优先 per-call，其次兜底，最后默认
        if MockProvider._call_count in MockProvider._call_scripts:
            script = MockProvider._call_scripts[MockProvider._call_count]
        elif MockProvider._fallback_script is not None:
            script = MockProvider._fallback_script
        else:
            # 默认脚本：直接回答
            script = [
                {"type": "text_delta", "content": "你好，我是 Mock LLM。"},
                {"type": "done"},
            ]
        for item in script:
            yield StreamEvent(
                type=item.get("type", "text_delta"),
                content=item.get("content"),
                tool_call_id=item.get("tool_call_id"),
                tool_name=item.get("tool_name"),
                tool_arguments=item.get("tool_arguments"),
                error=item.get("error"),
                usage=item.get("usage"),
            )
