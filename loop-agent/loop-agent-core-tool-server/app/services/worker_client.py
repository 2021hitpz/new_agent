"""调用 Worker 的 HTTP API。"""
from __future__ import annotations

import logging
from typing import Any

import httpx

from een.sdk.agents.state import state

logger = logging.getLogger(__name__)


def _client() -> httpx.AsyncClient:
    if state.http_client is None:
        state.http_client = httpx.AsyncClient(timeout=600.0)
    return state.http_client


async def call_worker_exec(
    command: str,
    worker_url: str,
    *,
    cwd: str | None = None,
    env: dict[str, str] | None = None,
    timeout: int = 120,
) -> dict[str, Any]:
    url = worker_url.rstrip("/") + "/process/exec"
    payload = {"command": command, "cwd": cwd, "env": env, "timeout": timeout}
    resp = await _client().post(url, json=payload, timeout=float(timeout + 10))
    resp.raise_for_status()
    return resp.json()


async def call_worker_fs_read(
    path: str, worker_url: str, *, offset: int = 0, limit: int = 2000
) -> dict[str, Any]:
    url = worker_url.rstrip("/") + "/fs/read"
    payload = {"path": path, "offset": offset, "limit": limit}
    resp = await _client().post(url, json=payload, timeout=30.0)
    resp.raise_for_status()
    return resp.json()


async def call_worker_fs_write(
    path: str, content: str, worker_url: str
) -> dict[str, Any]:
    url = worker_url.rstrip("/") + "/fs/write"
    payload = {"path": path, "content": content}
    resp = await _client().post(url, json=payload, timeout=60.0)
    resp.raise_for_status()
    return resp.json()


async def call_worker_fs_list(path: str, worker_url: str) -> dict[str, Any]:
    url = worker_url.rstrip("/") + "/fs/list"
    params = {"path": path}
    resp = await _client().get(url, params=params, timeout=30.0)
    resp.raise_for_status()
    return resp.json()


async def call_worker_fs_stat(path: str, worker_url: str) -> dict[str, Any]:
    url = worker_url.rstrip("/") + "/fs/stat"
    params = {"path": path}
    resp = await _client().get(url, params=params, timeout=30.0)
    resp.raise_for_status()
    return resp.json()


async def call_worker_fs_delete(path: str, worker_url: str) -> dict[str, Any]:
    url = worker_url.rstrip("/") + "/fs/delete"
    payload = {"path": path}
    resp = await _client().post(url, json=payload, timeout=30.0)
    resp.raise_for_status()
    return resp.json()


async def call_worker_process_start(
    command: str,
    worker_url: str,
    *,
    cwd: str | None = None,
    env: dict[str, str] | None = None,
) -> dict[str, Any]:
    url = worker_url.rstrip("/") + "/process/start"
    payload = {"command": command, "cwd": cwd, "env": env}
    resp = await _client().post(url, json=payload, timeout=30.0)
    resp.raise_for_status()
    return resp.json()


async def call_worker_process_kill(
    pid: str, worker_url: str, *, force: bool = False
) -> dict[str, Any]:
    url = worker_url.rstrip("/") + f"/process/{pid}/kill"
    payload = {"force": force}
    resp = await _client().post(url, json=payload, timeout=30.0)
    resp.raise_for_status()
    return resp.json()


async def call_worker_process_stdin(
    pid: str, data: str, worker_url: str
) -> dict[str, Any]:
    url = worker_url.rstrip("/") + f"/process/{pid}/stdin"
    payload = {"data": data}
    resp = await _client().post(url, json=payload, timeout=30.0)
    resp.raise_for_status()
    return resp.json()


async def call_worker_process_output(
    pid: str,
    worker_url: str,
    *,
    source: str = "stdout",
    tail: int = 200,
    filter_str: str | None = None,
) -> dict[str, Any]:
    url = worker_url.rstrip("/") + f"/process/{pid}/output"
    params: dict[str, Any] = {"source": source, "tail": tail}
    if filter_str:
        params["filter"] = filter_str
    resp = await _client().get(url, params=params, timeout=30.0)
    resp.raise_for_status()
    return resp.json()


async def call_worker_process_list(worker_url: str) -> dict[str, Any]:
    url = worker_url.rstrip("/") + "/process/list"
    resp = await _client().get(url, timeout=30.0)
    resp.raise_for_status()
    return resp.json()
