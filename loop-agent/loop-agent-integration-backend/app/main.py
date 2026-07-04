"""Integration Backend 入口。"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from een.sdk.db.engine import init_db
from een.sdk.redis_client.client import init_redis
from een.sdk.agents.state import init_state, close_state
from een.sdk.agents.server import create_tool_router
from .config import config

logging.basicConfig(level=logging.INFO)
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
    logger.info("Integration Backend 启动完成")
    yield
    await close_state()
    await rc.close()


def create_app() -> FastAPI:
    app = FastAPI(
        title="LoopAgent Integration Backend",
        version="0.1.0",
        lifespan=lifespan,
    )
    router = create_tool_router("integration", "app.services.tools")
    app.include_router(router)

    @app.get("/health")
    async def health() -> dict:
        return {"status": "ok", "service": "integration-backend"}

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host=config.host, port=config.port, reload=False)
