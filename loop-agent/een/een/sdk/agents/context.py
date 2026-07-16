"""SessionRequestContext + 上下文工具函数。

通过 FastAPI 中间件从请求头提取 session_key / worker_url / call_id / run_id，
存入 contextvar 供工具函数访问。
"""
from __future__ import annotations

import uuid
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any

from ..db.crud import get_session, get_session_env_vars
from ..db.engine import db_session


@dataclass
class SessionRequestContext:
    """单次 tool 调用的请求上下文。"""

    session_key: str = ""
    worker_url: str = ""
    call_id: str = ""
    run_id: str = ""
    account_id: int | None = None
    # 工具自己需要的额外信息
    extra: dict[str, Any] = field(default_factory=dict)


_ctx: ContextVar[SessionRequestContext | None] = ContextVar(
    "session_request_ctx", default=None
)


def set_request_context(ctx: SessionRequestContext) -> Any:
    return _ctx.set(ctx)


def reset_request_context(token: Any) -> None:
    _ctx.reset(token)


def get_request_context() -> SessionRequestContext:
    ctx = _ctx.get()
    if ctx is None:
        raise RuntimeError(
            "SessionRequestContext 未设置，请通过 set_request_context() 设置"
        )
    return ctx


def session_key() -> str:
    """当前请求的 session_key。"""
    return get_request_context().session_key


def worker_url() -> str:
    return get_request_context().worker_url


def call_id() -> str:
    return get_request_context().call_id


def run_id() -> str:
    return get_request_context().run_id


async def resolve_session(session_key: str) -> Any:
    """查询 session 行。"""
    async with db_session() as db:
        return await get_session(db, session_key)


async def resolve_env(session_key: str) -> dict[str, str]:
    """从 session_env_vars 表解析环境变量。"""
    async with db_session() as db:
        return await get_session_env_vars(db, session_key)


async def require_account_id() -> int:
    """通过当前 session 解析 account_id。"""
    sk = session_key()
    async with db_session() as db:
        s = await get_session(db, sk)
        if s is None:
            raise ValueError(f"session 不存在: {sk}")
        return s.account_id


def new_call_id() -> str:
    return uuid.uuid4().hex
