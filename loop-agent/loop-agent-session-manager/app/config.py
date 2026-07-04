"""Session Manager 配置。"""
from __future__ import annotations

import os


class Config:
    port: int = int(os.environ.get("SM_PORT", "28081"))
    host: str = os.environ.get("SM_HOST", "0.0.0.0")
    redis_url: str = os.environ.get(
        "REDIS_URL", "redis://:wx_agent_test@127.0.0.1:6379/0"
    )
    database_url: str = os.environ.get(
        "DATABASE_URL", "sqlite+aiosqlite:///./loop_agent.db"
    )
    # LLM 配置文件
    llm_config_file: str = os.environ.get("LLM_CONFIG_FILE", "config/llm_config.yaml")
    # 默认 LLM provider（在 llm_config.yaml 中可以定义多个）
    default_provider: str = os.environ.get("LLM_DEFAULT_PROVIDER", "default")
    # 超时恢复轮询间隔（秒）
    timeout_poll_interval: int = 30
    # waiting 超过多少秒视为卡住
    stuck_threshold: int = 120
    # 上下文压缩触发阈值（token 数）
    compaction_threshold: int = 12000


config = Config()
