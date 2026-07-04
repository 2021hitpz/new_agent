"""Worker 配置。"""
from __future__ import annotations

import os
from pathlib import Path


class Config:
    """Worker 运行配置。"""

    # 工作区根目录（worker 仅能访问此目录下的文件）
    workspace_root: Path = Path(
        os.environ.get("WORKER_WORKSPACE", "/tmp/loop-agent-workspace")
    )
    # 监听端口
    port: int = int(os.environ.get("WORKER_PORT", "28082"))
    host: str = os.environ.get("WORKER_HOST", "0.0.0.0")
    # 注入子进程的环境变量
    injected_env: dict[str, str] = {}


config = Config()
