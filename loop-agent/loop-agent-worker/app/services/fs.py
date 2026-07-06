"""文件系统操作封装（仅允许访问 workspace_root 内的路径）。"""
from __future__ import annotations

import base64
import mimetypes
import os
import shutil
from pathlib import Path

from fastapi import HTTPException

from ..config import config


def _resolve(path: str) -> Path:
    """把相对路径解析为 workspace 内的绝对路径，防止越界。"""
    root = config.workspace_root.resolve()
    root.mkdir(parents=True, exist_ok=True)
    if os.path.isabs(path):
        candidate = Path(path).resolve()
    else:
        candidate = (root / path).resolve()
    try:
        candidate.relative_to(root)
    except ValueError:
        raise HTTPException(
            status_code=403,
            detail=f"路径越界：{path} 不在 workspace 内 ({root})",
        )
    return candidate


async def fs_read(path: str, offset: int = 0, limit: int = 2000) -> dict:
    p = _resolve(path)
    if not p.exists() or not p.is_file():
        raise HTTPException(
            status_code=404, detail=f"文件不存在: {path}"
        )
    text = p.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    selected = lines[offset : offset + limit]
    return {
        "path": str(p.relative_to(config.workspace_root.resolve())),
        "content": "\n".join(selected),
        "total_lines": len(lines),
        "offset": offset,
        "limit": limit,
    }


async def fs_read_binary(path: str) -> dict:
    """读取二进制文件并返回 base64 编码内容（用于图片展示）。"""
    p = _resolve(path)
    if not p.exists() or not p.is_file():
        raise HTTPException(
            status_code=404, detail=f"文件不存在: {path}"
        )
    raw = p.read_bytes()
    b64 = base64.b64encode(raw).decode("ascii")
    mime_type, _ = mimetypes.guess_type(str(p))
    if not mime_type:
        mime_type = "application/octet-stream"
    return {
        "path": str(p.relative_to(config.workspace_root.resolve())),
        "data": b64,
        "mime_type": mime_type,
    }


async def fs_write(path: str, content: str) -> dict:
    p = _resolve(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    return {
        "path": str(p.relative_to(config.workspace_root.resolve())),
        "bytes": len(content.encode("utf-8")),
    }


async def fs_list(path: str = ".") -> dict:
    p = _resolve(path)
    if not p.exists():
        raise HTTPException(status_code=404, detail=f"路径不存在: {path}")
    if p.is_file():
        return {"path": str(p), "entries": []}
    entries = []
    for child in sorted(p.iterdir()):
        stat = child.stat()
        entries.append(
            {
                "name": child.name,
                "path": str(child.relative_to(config.workspace_root.resolve())),
                "is_dir": child.is_dir(),
                "is_file": child.is_file(),
                "size": stat.st_size,
                "modified": stat.st_mtime,
            }
        )
    return {"path": str(p), "entries": entries}


async def fs_stat(path: str) -> dict:
    p = _resolve(path)
    if not p.exists():
        raise HTTPException(status_code=404, detail=f"路径不存在: {path}")
    s = p.stat()
    return {
        "path": str(p),
        "is_dir": p.is_dir(),
        "is_file": p.is_file(),
        "size": s.st_size,
        "mode": oct(s.st_mode),
        "mtime": s.st_mtime,
        "ctime": s.st_ctime,
    }


async def fs_delete(path: str) -> dict:
    p = _resolve(path)
    if not p.exists():
        raise HTTPException(status_code=404, detail=f"路径不存在: {path}")
    if p.is_dir():
        shutil.rmtree(p)
    else:
        p.unlink()
    return {"path": str(p), "deleted": True}


def workspace_info() -> dict:
    root = config.workspace_root.resolve()
    root.mkdir(parents=True, exist_ok=True)
    return {
        "workspace": str(root),
        "capabilities": ["fs.read", "fs.read-binary", "fs.write", "fs.list", "fs.stat", "fs.delete",
                         "process.exec", "process.start", "process.kill",
                         "process.stdin", "process.output", "process.list"],
    }
