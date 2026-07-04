"""Skill Manager 配置。"""
from __future__ import annotations

import os
from pathlib import Path


class Config:
    port: int = int(os.environ.get("SKM_PORT", "38086"))
    host: str = os.environ.get("SKM_HOST", "0.0.0.0")
    redis_url: str = os.environ.get(
        "REDIS_URL", "redis://:wx_agent_test@127.0.0.1:6379/0"
    )
    database_url: str = os.environ.get(
        "DATABASE_URL", "sqlite+aiosqlite:///./loop_agent.db"
    )
    session_manager_url: str = os.environ.get(
        "SESSION_MANAGER_URL", "http://session-manager:28081"
    )
    self_url: str = os.environ.get("SELF_URL", "http://skill-manager:38086")
    # SKILL.md 文件存放目录
    skills_dir: Path = Path(os.environ.get("SKILLS_DIR", "./skills"))


config = Config()
