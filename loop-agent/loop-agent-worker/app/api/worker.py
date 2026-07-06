"""Worker HTTP API: /fs/* + /process/* + /workspace。"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..services import fs, process
from ..config import config


router = APIRouter()


# ──────────────── 请求模型 ────────────────
class FsReadReq(BaseModel):
    path: str
    offset: int = 0
    limit: int = 2000


class FsReadBinaryReq(BaseModel):
    path: str


class FsWriteReq(BaseModel):
    path: str
    content: str


class FsDeleteReq(BaseModel):
    path: str


class ExecReq(BaseModel):
    command: str
    cwd: str | None = None
    env: dict[str, str] | None = None
    timeout: int = 120


class StartReq(BaseModel):
    command: str
    cwd: str | None = None
    env: dict[str, str] | None = None


class KillReq(BaseModel):
    force: bool = False


class StdinReq(BaseModel):
    data: str


# ──────────────── 文件系统 ────────────────
@router.get("/fs/stat")
@router.post("/fs/stat")
async def fs_stat(path: str = "") -> dict:
    return await fs.fs_stat(path)


@router.post("/fs/read")
async def fs_read(body: FsReadReq) -> dict:
    return await fs.fs_read(body.path, body.offset, body.limit)


@router.post("/fs/read-binary")
async def fs_read_binary(body: FsReadBinaryReq) -> dict:
    return await fs.fs_read_binary(body.path)


@router.post("/fs/write")
async def fs_write(body: FsWriteReq) -> dict:
    return await fs.fs_write(body.path, body.content)


@router.get("/fs/list")
async def fs_list(path: str = ".") -> dict:
    return await fs.fs_list(path)


@router.post("/fs/delete")
async def fs_delete(body: FsDeleteReq) -> dict:
    return await fs.fs_delete(body.path)


# ──────────────── 进程管理 ────────────────
@router.post("/process/exec")
async def process_exec(body: ExecReq) -> dict:
    return await process.exec_command(
        body.command, cwd=body.cwd, env=body.env, timeout=body.timeout
    )


@router.post("/process/start")
async def process_start(body: StartReq) -> dict:
    h = process.start_process(body.command, cwd=body.cwd, env=body.env)
    return h.to_dict()


@router.get("/process/list")
async def process_list() -> dict:
    return {"processes": process.list_processes()}


@router.get("/process/{pid}")
async def process_get(pid: str) -> dict:
    h = process.get_process(pid)
    if h is None:
        raise HTTPException(status_code=404, detail="进程不存在")
    return h.to_dict()


@router.get("/process/{pid}/output")
async def process_output(
    pid: str,
    source: str = "stdout",
    tail: int = 200,
    filter: str | None = None,
) -> dict:
    return process.read_output(
        pid, source=source, tail=tail, filter_str=filter
    )


@router.post("/process/{pid}/kill")
async def process_kill(pid: str, body: KillReq | None = None) -> dict:
    force = body.force if body else False
    return process.kill_process(pid, force=force)


@router.post("/process/{pid}/stdin")
async def process_stdin(pid: str, body: StdinReq) -> dict:
    return process.write_stdin(pid, body.data)


# ──────────────── 工作区 ────────────────
@router.get("/workspace")
async def workspace() -> dict:
    return fs.workspace_info()


@router.get("/health")
async def health() -> dict:
    return {
        "status": "ok",
        "workspace": str(config.workspace_root.resolve()),
        "processes": len(process.list_processes()),
    }
