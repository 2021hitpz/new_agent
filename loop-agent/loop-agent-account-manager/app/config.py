"""Account Manager 配置。"""
from __future__ import annotations

import os


class Config:
    port: int = int(os.environ.get("AM_PORT", "28080"))
    host: str = os.environ.get("AM_HOST", "0.0.0.0")
    # Redis URL（同其他服务共享）
    redis_url: str = os.environ.get(
        "REDIS_URL", "redis://:wx_agent_test@127.0.0.1:6379/0"
    )
    database_url: str = os.environ.get(
        "DATABASE_URL", "sqlite+aiosqlite:///./loop_agent.db"
    )
    # 工具服务器注册时拉取 manifest 的超时
    manifest_timeout: float = 10.0


config = Config()
