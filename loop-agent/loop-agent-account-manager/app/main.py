"""Account Manager 服务入口。"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from een.sdk.agents.state import close_state, init_state
from een.sdk.db.engine import init_db
from een.sdk.observability import add_observability_endpoints, setup_json_logging
from een.sdk.redis_client.client import init_redis
from een.sdk.security import AuthMiddleware
from fastapi import FastAPI

from .api import account, config_sync, events, sessions, tool_servers, worker
from .config import config

setup_json_logging("account-manager")
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 初始化 DB
    await init_db(config.database_url)
    # 初始化 Redis
    rc = await init_redis(config.redis_url)
    # 初始化全局 state
    await init_state(redis_client=rc, self_url=f"http://account-manager:{config.port}")
    logger.info("Account Manager 启动完成")
    yield
    await close_state()
    await rc.close()


def create_app() -> FastAPI:
    app = FastAPI(
        title="LoopAgent Account Manager",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.include_router(account.router)
    app.include_router(sessions.router)
    app.include_router(tool_servers.router)
    app.include_router(worker.router)
    app.include_router(events.router)
    app.include_router(config_sync.router)
    add_observability_endpoints(app)
    app.add_middleware(AuthMiddleware)

    @app.get("/health")
    async def health() -> dict:
        return {"status": "ok", "service": "account-manager"}

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host=config.host, port=config.port, reload=False)
