"""全局 state：http_client / db session factory / redis / LLM 配置。"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import httpx

from ..redis_client.client import RedisClient


@dataclass
class AppState:
    """进程内全局单例 state。"""

    http_client: httpx.AsyncClient | None = None
    redis: RedisClient | None = None
    llm_config: dict[str, Any] = field(default_factory=dict)
    session_manager_url: str = ""
    self_url: str = ""  # 当前 tool-server 自己的 URL（用于 tool-result 回调）


state = AppState()


async def init_state(
    redis_client: RedisClient | None = None,
    llm_config: dict[str, Any] | None = None,
    session_manager_url: str = "",
    self_url: str = "",
) -> None:
    """初始化全局 state。在 app lifespan 中调用。"""
    if state.http_client is None:
        state.http_client = httpx.AsyncClient(timeout=600.0)
    if redis_client is not None:
        state.redis = redis_client
    if llm_config is not None:
        state.llm_config = llm_config
    state.session_manager_url = session_manager_url
    state.self_url = self_url


async def close_state() -> None:
    if state.http_client is not None:
        await state.http_client.aclose()
        state.http_client = None
