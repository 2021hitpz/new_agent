"""根据配置创建 LLM provider。"""
from __future__ import annotations

from typing import Any

from .anthropic_provider import AnthropicProvider
from .base import LLMProvider
from .mock_provider import MockProvider
from .openai_provider import OpenAIProvider


def create_provider_from_config(cfg: dict[str, Any]) -> LLMProvider:
    """cfg 例：
    {
        "provider": "openai",
        "api_key": "sk-xxx",
        "base_url": "https://api.deepseek.com/v1",
        "model": "deepseek-chat",
        "auth_header": "api-key",          # 可选，自定义认证 header 名
        "extra_headers": {"X-Custom": "v"}  # 可选，额外 header
    }

    provider: replay 时需要额外字段：
    - event_sequences: 预录的事件序列（list[list[dict]]）
    - 或 session_key: 从 DB 加载 trace（需要 async 调用 load_trace_for_replay）
    """
    provider = (cfg.get("provider") or "openai").lower()
    api_key = cfg.get("api_key") or ""
    base_url = cfg.get("base_url")
    auth_header = cfg.get("auth_header")
    extra_headers = cfg.get("extra_headers")
    # openai/anthropic provider 共用的 kwargs
    common_kwargs = {"auth_header": auth_header, "extra_headers": extra_headers}
    if provider == "mock":
        scripts = cfg.get("scripts")
        return MockProvider(
            api_key or "mock", base_url or "http://mock", scripts=scripts
        )
    if provider == "replay":
        # 延迟导入避免循环依赖（harness.replay → llm.base → llm.__init__ → factory）
        from ..harness.replay import ReplayProvider

        event_sequences = cfg.get("event_sequences") or []
        return ReplayProvider(
            event_sequences,
            api_key=api_key or "replay",
            base_url=base_url or "http://replay",
        )
    if provider == "anthropic":
        return AnthropicProvider(
            api_key, base_url or "https://api.anthropic.com", **common_kwargs
        )
    if provider == "openai":
        return OpenAIProvider(
            api_key, base_url or "https://api.openai.com/v1", **common_kwargs
        )
    raise ValueError(f"不支持的 LLM provider: {provider}")
