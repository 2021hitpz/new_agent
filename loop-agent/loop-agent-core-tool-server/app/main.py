"""Core Tool Server 入口。"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from een.sdk.agents.server import create_tool_router
from een.sdk.agents.state import close_state, init_state
from een.sdk.agents.tool import register_tool_group
from een.sdk.db.engine import init_db
from een.sdk.observability import add_observability_endpoints, setup_json_logging
from een.sdk.redis_client.client import init_redis
from een.sdk.security import AuthMiddleware
from fastapi import FastAPI

from .config import config

setup_json_logging("core-tool-server")
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db(config.database_url)
    rc = await init_redis(config.redis_url)
    await init_state(
        redis_client=rc,
        self_url=config.self_url,
        session_manager_url=config.session_manager_url,
    )
    logger.info("Core Tool Server 启动完成")
    yield
    await close_state()
    await rc.close()


def create_app() -> FastAPI:
    app = FastAPI(
        title="LoopAgent Core Tool Server",
        version="0.1.0",
        lifespan=lifespan,
    )
    # 注册 tool group（必须在 create_tool_router 之前，因为 router 会扫描包并触发 @tool 注册，
    # 但 group 是显式注册的）
    register_tool_group(
        "memory",
        "记忆类工具：持久化存储和检索 session 范围的文本记忆",
        ["memory.read", "memory.write", "memory.search", "memory.delete"],
    )
    register_tool_group(
        "process",
        "进程管理工具：启动、监控、控制后台进程",
        ["process.start", "process.kill", "process.stdin", "process.output", "process.list"],
    )
    register_tool_group(
        "plan",
        "计划与反思工具：制定步骤计划、跟踪进度、反思调整",
        ["plan.create", "plan.update", "plan.reflect"],
    )
    register_tool_group(
        "photography",
        "AI 摄影师工具：技术分析、相似聚类、审美画像读写与反馈学习",
        [
            "photography.profile",
            "photography.feedback",
            "photography.analyze",
            "photography.cluster",
            "photography.selection",
            "photography.profile_delete",
            "photography.profile_clear",
        ],
    )

    # 自动扫描 app.services.tools 包，注册所有 @tool 装饰的工具
    router = create_tool_router("core", "app.services.tools")
    app.include_router(router)
    add_observability_endpoints(app)
    app.add_middleware(AuthMiddleware)

    @app.get("/health")
    async def health() -> dict:
        return {"status": "ok", "service": "core-tool-server"}

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host=config.host, port=config.port, reload=False)
