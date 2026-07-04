"""根据配置创建 LLM provider。"""
from __future__ import annotations

from typing import Any

from .base import LLMProvider
from .openai_provider import OpenAIProvider
from .anthropic_provider import AnthropicProvider
from .mock_provider import MockProvider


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
    if provider == "anthropic":
        return AnthropicProvider(
            api_key, base_url or "https://api.anthropic.com", **common_kwargs
        )
    if provider == "openai":
        return OpenAIProvider(
            api_key, base_url or "https://api.openai.com/v1", **common_kwargs
        )
    raise ValueError(f"不支持的 LLM provider: {provider}")
