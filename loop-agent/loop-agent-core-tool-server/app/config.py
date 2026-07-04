"""Core Tool Server 配置。"""
from __future__ import annotations

import os


class Config:
    port: int = int(os.environ.get("CTS_PORT", "38083"))
    host: str = os.environ.get("CTS_HOST", "0.0.0.0")
    redis_url: str = os.environ.get(
        "REDIS_URL", "redis://:wx_agent_test@127.0.0.1:6379/0"
    )
    database_url: str = os.environ.get(
        "DATABASE_URL", "sqlite+aiosqlite:///./loop_agent.db"
    )
    # Session Manager URL（用于 tool-result / notify 回调）
    session_manager_url: str = os.environ.get(
        "SESSION_MANAGER_URL", "http://session-manager:28081"
    )
    self_url: str = os.environ.get(
        "SELF_URL", "http://core-tool-server:38083"
    )


config = Config()
