"""Integration Backend 配置。"""
from __future__ import annotations

import os


class Config:
    port: int = int(os.environ.get("INT_PORT", "38085"))
    host: str = os.environ.get("QW_HOST", "0.0.0.0")
    redis_url: str = os.environ.get(
        "REDIS_URL", "redis://:wx_agent_test@127.0.0.1:6379/0"
    )
    database_url: str = os.environ.get(
        "DATABASE_URL", "sqlite+aiosqlite:///./loop_agent.db"
    )
    session_manager_url: str = os.environ.get(
        "SESSION_MANAGER_URL", "http://session-manager:28081"
    )
    self_url: str = os.environ.get("SELF_URL", "http://integration-backend:38085")
    # 企微/4S 后端服务 URL
    wxcli_base_url: str = os.environ.get(
        "WXCLI_BASE_URL", "https://wxcli.example.com"
    )
    login_api_url: str = os.environ.get(
        "LOGIN_API_URL", "https://login.example.com"
    )


config = Config()
