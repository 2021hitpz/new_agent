"""Session Manager 服务入口。"""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from een.sdk.db.engine import init_db
from een.sdk.redis_client.client import init_redis
from een.sdk.agents.state import init_state, close_state
from .api import chat, sessions, llm_config
from .config import config
from .services.tool_timeout import run_timeout_daemon

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db(config.database_url)
    rc = await init_redis(config.redis_url)
    await init_state(
        redis_client=rc,
        self_url=f"http://session-manager:{config.port}",
        session_manager_url=f"http://session-manager:{config.port}",
    )
    # 启动超时恢复守护
    daemon_task = asyncio.create_task(
        run_timeout_daemon(
            interval=config.timeout_poll_interval,
            stuck_threshold=config.stuck_threshold,
        )
    )
    logger.info("Session Manager 启动完成")
    yield
    daemon_task.cancel()
    try:
        await daemon_task
    except asyncio.CancelledError:
        pass
    await close_state()
    await rc.close()


def create_app() -> FastAPI:
    app = FastAPI(
        title="LoopAgent Session Manager",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.include_router(chat.router)
    app.include_router(sessions.router)
    app.include_router(llm_config.router)

    @app.get("/health")
    async def health() -> dict:
        return {"status": "ok", "service": "session-manager"}

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host=config.host, port=config.port, reload=False)
