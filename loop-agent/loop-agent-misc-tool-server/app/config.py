"""Misc Tool Server 配置。"""
from __future__ import annotations

import os


class Config:
    port: int = int(os.environ.get("MTS_PORT", "38084"))
    host: str = os.environ.get("MTS_HOST", "0.0.0.0")
    redis_url: str = os.environ.get(
        "REDIS_URL", "redis://:wx_agent_test@127.0.0.1:6379/0"
    )
    database_url: str = os.environ.get(
        "DATABASE_URL", "sqlite+aiosqlite:///./loop_agent.db"
    )
    session_manager_url: str = os.environ.get(
        "SESSION_MANAGER_URL", "http://session-manager:28081"
    )
    self_url: str = os.environ.get("SELF_URL", "http://misc-tool-server:38084")


config = Config()
