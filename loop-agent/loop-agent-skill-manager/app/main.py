"""Skill Manager 入口。"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from een.sdk.agents.server import create_tool_router
from een.sdk.agents.state import close_state, init_state
from een.sdk.db.engine import init_db
from een.sdk.observability import add_observability_endpoints, setup_json_logging
from een.sdk.redis_client.client import init_redis
from een.sdk.security import AuthMiddleware
from fastapi import FastAPI

from .api import skill as skill_api
from .config import config

setup_json_logging("skill-manager")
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
    # 确保 skills_dir 存在
    config.skills_dir.mkdir(parents=True, exist_ok=True)
    logger.info(
        "Skill Manager 启动完成, skills_dir=%s", config.skills_dir
    )
    yield
    await close_state()
    await rc.close()


def create_app() -> FastAPI:
    app = FastAPI(
        title="LoopAgent Skill Manager",
        version="0.1.0",
        lifespan=lifespan,
    )
    # 管理 API
    app.include_router(skill_api.router, prefix="/api/v1")
    # 工具 API（/tools/manifest + /tools/invoke）
    # 注意：skill 工具注册到 "app.api.skill" 模块中（通过 @tool 装饰器）
    # 但 create_tool_router 会扫描指定包，所以我们需要把 skill 工具也放在
    # 一个可扫描的位置。这里我们手动触发 skill_api 模块的导入（已经导入），
    # 然后用空包扫描（不会重复注册其他工具）。
    router = create_tool_router("skill-manager", "app.api")  # app.api 包下有 skill.py
    app.include_router(router)
    add_observability_endpoints(app)
    app.add_middleware(AuthMiddleware)

    @app.get("/health")
    async def health() -> dict:
        return {"status": "ok", "service": "skill-manager"}

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host=config.host, port=config.port, reload=False)
