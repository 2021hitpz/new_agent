"""create_tool_router(name, tools_package) — 自动扫描工具包并注册路由。

每个 Tool Server 在 main.py 中：
    from een.sdk.agents import create_tool_router

    app.include_router(create_tool_router("core", "app.services.tools"))

会自动：
1. import 包下所有模块（触发 @tool 注册）
2. 暴露 GET  /tools/manifest   — 返回所有工具的 JSON 清单
3. 暴露 POST /tools/invoke      — 调用工具，自动 spawn_normal_task
"""
from __future__ import annotations

import asyncio
import importlib
import json
import pkgutil
import logging
from typing import Any

from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel

from .context import (
    SessionRequestContext,
    set_request_context,
    reset_request_context,
)
from .models import ToolEntry, ToolResult
from .state import state
from .tool import get_registered_tools, get_tool_groups
from .background import spawn_normal_task

logger = logging.getLogger(__name__)


def _import_submodules(package_name: str) -> None:
    """递归导入包下所有子模块，触发 @tool 注册。"""
    try:
        pkg = importlib.import_module(package_name)
    except ModuleNotFoundError:
        logger.warning("工具包 %s 不存在", package_name)
        return
    if not hasattr(pkg, "__path__"):
        return
    for module_info in pkgutil.walk_packages(
        pkg.__path__, prefix=f"{package_name}."
    ):
        try:
            importlib.import_module(module_info.name)
        except Exception as e:
            logger.exception("导入 %s 失败: %s", module_info.name, e)


def _entry_to_manifest(entry: ToolEntry) -> dict[str, Any]:
    return {
        "name": entry.name,
        "description": entry.description,
        "parameters": entry.parameters,
        "timeout_seconds": entry.timeout_seconds,
        "required_env": entry.required_env,
        "optional_env": entry.optional_env,
        "tool_type": entry.tool_type,
        "group_key": entry.group_key,
    }


class InvokeRequest(BaseModel):
    """工具调用请求。"""

    tool_name: str
    arguments: dict[str, Any] = {}
    # 以下字段也可通过 header 传
    session_key: str | None = None
    worker_url: str | None = None
    call_id: str | None = None
    run_id: str | None = None


def create_tool_router(
    server_name: str,
    tools_package: str,
    *,
    prefix: str = "",
) -> APIRouter:
    """创建工具路由器。

    Args:
        server_name: Tool Server 名称（如 "core"）
        tools_package: 工具所在 Python 包路径（如 "app.services.tools"）
        prefix: 路由前缀（可选）
    """
    _import_submodules(tools_package)

    router = APIRouter(prefix=prefix)

    @router.get("/tools/manifest")
    async def manifest() -> dict[str, Any]:
        tools = get_registered_tools()
        groups = get_tool_groups()
        return {
            "server_name": server_name,
            "tools": [_entry_to_manifest(e) for e in tools.values()],
            "groups": [
                {"name": g, "children": children}
                for g, children in groups.items()
            ],
        }

    @router.post("/tools/invoke")
    async def invoke(
        body: InvokeRequest,
        request: Request,
        x_session_key: str | None = Header(None, alias="X-Session-Key"),
        x_worker_url: str | None = Header(None, alias="X-Worker-Url"),
        x_call_id: str | None = Header(None, alias="X-Call-Id"),
        x_run_id: str | None = Header(None, alias="X-Run-Id"),
    ) -> dict[str, Any]:
        entry = get_registered_tools().get(body.tool_name)
        if entry is None:
            raise HTTPException(
                status_code=404,
                detail=f"工具 '{body.tool_name}' 未注册",
            )
        sk = body.session_key or x_session_key or ""
        wurl = body.worker_url or x_worker_url or ""
        cid = body.call_id or x_call_id or ""
        rid = body.run_id or x_run_id or ""
        if not sk:
            raise HTTPException(
                status_code=400, detail="缺少 session_key"
            )
        ctx = SessionRequestContext(
            session_key=sk,
            worker_url=wurl,
            call_id=cid,
            run_id=rid,
        )

        handler = entry.handler
        if handler is None:
            raise HTTPException(
                status_code=500, detail=f"工具 {body.tool_name} 无 handler"
            )

        params_cls = entry.params_cls

        try:
            if params_cls is not None:
                params_obj = params_cls(**body.arguments)
                coro = handler(params_obj)
            else:
                coro = handler(**body.arguments)
        except Exception as e:
            logger.exception("参数解析失败 tool=%s: %s", body.tool_name, e)
            return {"ok": False, "error": f"参数错误: {e}"}

        # 通过 spawn_normal_task fire-and-forget 执行
        token = set_request_context(ctx)
        try:
            spawn_normal_task(coro, tool_name=body.tool_name)
        finally:
            reset_request_context(token)

        return {
            "ok": True,
            "message": f"工具 {body.tool_name} 已异步启动，结果将通过 /tool-result 回调",
            "call_id": cid,
        }

    @router.get("/tools")
    async def list_tools() -> dict[str, Any]:
        return await manifest()

    return router
