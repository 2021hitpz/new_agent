"""共享 pytest fixture。

- setup_db: 临时 SQLite DB
- clear_hooks: 每个测试前清除 hook 注册（autouse）
- setup_redis: 连接本地 Redis（CI 中用 service container）
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import pytest
import pytest_asyncio

# 确保能找到 een 包
sys.path.insert(0, str(Path(__file__).parent.parent))


@pytest_asyncio.fixture
async def setup_db():
    """临时 SQLite DB，测试完自动删除。"""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name
    db_url = f"sqlite+aiosqlite:///{db_path}"
    from een.sdk.db.engine import init_db

    await init_db(db_url)
    yield db_url
    try:
        os.unlink(db_path)
    except OSError:
        pass


@pytest.fixture(autouse=True)
def clear_hooks():
    """每个测试前清除所有 hook 注册，避免测试间污染。"""
    from een.sdk.harness import clear_hooks as _clear

    _clear()
    yield
    _clear()


@pytest_asyncio.fixture
async def setup_redis():
    """连接本地 Redis。CI 中用 service container 提供。

    如果本地 Redis 不可用，跳过测试。
    """
    from een.sdk.redis_client.client import RedisClient

    rc = RedisClient()
    try:
        await rc.connect()
    except Exception as e:
        pytest.skip(f"Redis 不可用: {e}")
    yield rc
    await rc.close()
