"""Worker 服务入口。"""
from __future__ import annotations

import logging

from een.sdk.observability import add_observability_endpoints, setup_json_logging
from een.sdk.security import AuthMiddleware
from fastapi import FastAPI

from .api import env, worker
from .config import config

setup_json_logging("worker")
logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    app = FastAPI(title="LoopAgent Worker", version="0.1.0")
    app.include_router(worker.router)
    app.include_router(env.router)
    add_observability_endpoints(app)
    app.add_middleware(AuthMiddleware)

    @app.on_event("startup")
    async def _startup() -> None:
        config.workspace_root.mkdir(parents=True, exist_ok=True)

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=config.host,
        port=config.port,
        reload=False,
    )
