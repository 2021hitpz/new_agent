"""httpx 封装：统一的 GET/POST JSON 调用 + 错误处理。"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx


@dataclass
class HttpResponse:
    ok: httpx.Response | None
    error: str | None


async def post_json(
    client: httpx.AsyncClient,
    url: str,
    payload: dict[str, Any],
    *,
    timeout: float = 30.0,
    headers: dict[str, str] | None = None,
) -> HttpResponse:
    try:
        resp = await client.post(
            url, json=payload, timeout=timeout, headers=headers or {}
        )
        return HttpResponse(ok=resp, error=None)
    except httpx.HTTPError as e:
        return HttpResponse(ok=None, error=str(e))


async def get_json(
    client: httpx.AsyncClient,
    url: str,
    *,
    timeout: float = 30.0,
    headers: dict[str, str] | None = None,
) -> HttpResponse:
    try:
        resp = await client.get(
            url, timeout=timeout, headers=headers or {}
        )
        return HttpResponse(ok=resp, error=None)
    except httpx.HTTPError as e:
        return HttpResponse(ok=None, error=str(e))
