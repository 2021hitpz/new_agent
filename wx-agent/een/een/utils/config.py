"""配置加载：从 YAML 文件读取配置。"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml


def load_yaml(path: str | Path) -> dict[str, Any]:
    p = Path(path)
    if not p.exists():
        return {}
    with p.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return data or {}


def load_config(filename: str, env_var: str | None = None) -> dict[str, Any]:
    """加载 config/{filename}。允许通过 env_var 覆盖路径。"""
    if env_var and os.environ.get(env_var):
        return load_yaml(os.environ[env_var])
    # 默认在项目根 config/ 目录下
    candidates = [
        Path(os.environ.get("CONFIG_DIR", "./config")) / filename,
        Path("./config") / filename,
        Path(filename),
    ]
    for c in candidates:
        if c.exists():
            return load_yaml(c)
    return {}
