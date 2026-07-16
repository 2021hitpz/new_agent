"""API Key 鉴权中间件。

从 `Authorization: Bearer <key>` 或 `X-API-Key: <key>` header 提取 token，
与 `LOOP_AGENT_API_KEYS` 环境变量（逗号分隔）比对。

- 环境变量为空时跳过鉴权（开发模式）
- 公开路径跳过：/health /readyz /metrics /docs /redoc /openapi.json
"""
from __future__ import annotations

import logging
import os

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

logger = logging.getLogger(__name__)

# 公开路径前缀（不需要鉴权）
PUBLIC_PATHS = ("/health", "/readyz", "/metrics", "/docs", "/redoc", "/openapi.json")


def _get_valid_api_keys() -> list[str]:
    """从环境变量读取有效的 API Key 列表。"""
    raw = os.environ.get("LOOP_AGENT_API_KEYS", "").strip()
    if not raw:
        return []
    return [k.strip() for k in raw.split(",") if k.strip()]


def _extract_token(request: Request) -> str | None:
    """从请求 header 中提取 token。

    优先 Authorization: Bearer <key>，其次 X-API-Key: <key>。
    """
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        return auth_header[7:].strip()

    x_api_key = request.headers.get("X-API-Key", "")
    if x_api_key:
        return x_api_key.strip()

    return None


class AuthMiddleware(BaseHTTPMiddleware):
    """API Key 鉴权中间件。

    行为：
    - LOOP_AGENT_API_KEYS 为空 → 跳过鉴权（开发模式）
    - 公开路径 → 跳过
    - 有效 token → 放行
    - 无 token → 401 Unauthorized
    - 错误 token → 401 Unauthorized
    """

    async def dispatch(
        self, request: Request, call_next
    ) -> Response:
        # 公开路径跳过
        path = request.url.path
        if any(path == p or path.startswith(p) for p in PUBLIC_PATHS):
            return await call_next(request)

        valid_keys = _get_valid_api_keys()
        # 无配置 → 开发模式，跳过鉴权
        if not valid_keys:
            return await call_next(request)

        token = _extract_token(request)
        if not token:
            return JSONResponse(
                status_code=401,
                content={"detail": "missing API key"},
            )

        if token not in valid_keys:
            return JSONResponse(
                status_code=401,
                content={"detail": "invalid API key"},
            )

        return await call_next(request)
