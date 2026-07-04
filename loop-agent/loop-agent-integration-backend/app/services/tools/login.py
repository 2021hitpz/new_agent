"""login / login.check 工具：登录态管理。"""
from __future__ import annotations

import logging

import httpx

from een.sdk.agents import tool, ToolParams, ToolResult, session_key, resolve_env
from een.sdk.agents.state import state
from ...config import config as qw_config  # noqa: TID252

logger = logging.getLogger(__name__)


class LoginParams(ToolParams):
    username: str
    password: str


@tool(
    name="login",
    description="用户登录，获取 token。返回的 token 会写入 session env_vars 供后续工具使用。",
    timeout_seconds=15,
)
async def login(params: LoginParams) -> ToolResult:
    sk = session_key()
    try:
        url = qw_config.login_api_url.rstrip("/") + "/api/login"
        client = state.http_client or httpx.AsyncClient(timeout=15.0)
        resp = await client.post(
            url,
            json={"username": params.username, "password": params.password},
            timeout=15.0,
        )
        if resp.status_code != 200:
            return ToolResult(
                content=f"[login HTTP {resp.status_code}] {resp.text[:300]}",
                is_error=True,
            )
        data = resp.json()
    except Exception as e:
        return ToolResult(
            content=f"[login 失败] {e}", is_error=True
        )
    token = data.get("token", "")
    if not token:
        return ToolResult(content="[login] 服务未返回 token", is_error=True)
    # 写入 session env_vars（通过 account-manager API；简化为直接 DB 写）
    from een.sdk.db.engine import db_session
    from een.sdk.db import crud
    async with db_session() as db:
        await crud.set_session_env(db, sk, "LOGIN_TOKEN", token)
    return ToolResult(
        content=(
            f"登录成功。用户: {params.username}\n"
            f"token 已写入 session env_vars (LOGIN_TOKEN)。\n"
            f"token 预览: {token[:30]}..."
        )
    )


class LoginCheckParams(ToolParams):
    pass


@tool(
    name="login.check",
    description="检查当前 session 的登录态是否有效。",
    timeout_seconds=10,
)
async def login_check(params: LoginCheckParams) -> ToolResult:
    sk = session_key()
    env_vars = await resolve_env(sk)
    token = env_vars.get("LOGIN_TOKEN")
    if not token:
        return ToolResult(
            content="[login.check] 当前 session 未登录（无 LOGIN_TOKEN）",
            is_error=True,
        )
    try:
        url = qw_config.login_api_url.rstrip("/") + "/api/login/check"
        client = state.http_client or httpx.AsyncClient(timeout=10.0)
        resp = await client.post(
            url, json={"token": token}, timeout=10.0
        )
        if resp.status_code != 200:
            return ToolResult(
                content=f"[login.check] token 无效 (HTTP {resp.status_code})",
                is_error=True,
            )
        data = resp.json()
    except Exception as e:
        return ToolResult(
            content=f"[login.check 失败] {e}", is_error=True
        )
    return ToolResult(
        content=(
            f"登录态有效。\n"
            f"用户: {data.get('username', '?')}\n"
            f"过期时间: {data.get('expires_at', '?')}"
        )
    )
