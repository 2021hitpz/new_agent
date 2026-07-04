"""环境变量级联：account_env_vars → session_env_vars。"""
from __future__ import annotations

from typing import Any

from een.sdk.db.engine import db_session
from een.sdk.db import crud


async def cascade_env_to_sessions(
    account_id: int, env_vars: dict[str, str]
) -> int:
    """把 account 级别的 env_vars 同步到该 account 下所有 session。

    已存在的 session_env_var 会被覆盖；不存在的会创建。
    返回受影响的 session 数量。
    """
    count = 0
    async with db_session() as db:
        sessions = await crud.list_account_sessions(db, account_id)
        for s in sessions:
            for name, value in env_vars.items():
                await crud.set_session_env(db, s.key, name, value)
            count += 1
    return count


async def cascade_account_env_to_session(
    session_key: str, account_id: int
) -> dict[str, str]:
    """创建 session 时：把 account env_vars 复制到 session env_vars。

    返回复制后的 env_vars 字典。
    """
    async with db_session() as db:
        env_vars = await crud.get_account_env_vars(db, account_id)
        for name, value in env_vars.items():
            await crud.set_session_env(db, session_key, name, value)
    return env_vars
