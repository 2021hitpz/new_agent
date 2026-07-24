"""Session Manager 服务入口。"""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from een.sdk.agents.state import close_state, init_state
from een.sdk.db.engine import init_db
from een.sdk.harness.resilience import install_resilience_hooks
from een.sdk.observability import (
    add_observability_endpoints,
    install_metrics_hooks,
    setup_json_logging,
)
from een.sdk.redis_client.client import init_redis
from een.sdk.security import AuthMiddleware, install_audit_hooks
from fastapi import FastAPI

from .api import aesthetic, chat, eval, llm_config, sessions
from .config import config
from .services.tool_timeout import run_timeout_daemon
from .services.trace_recorder import install_trace_recorder

setup_json_logging("session-manager")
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
    # 安装 trace recorder（通过 hook 自动录制每轮 LLM 交互）
    install_trace_recorder()
    # 安装 Prometheus 指标采集 hook
    install_metrics_hooks()
    # 安装熔断器 hook
    install_resilience_hooks()
    # 安装审计日志 hook
    install_audit_hooks()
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
    app.include_router(aesthetic.router)
    app.include_router(llm_config.router)
    app.include_router(eval.router)
    add_observability_endpoints(app)
    app.add_middleware(AuthMiddleware)

    @app.get("/health")
    async def health() -> dict:
        return {"status": "ok", "service": "session-manager"}

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host=config.host, port=config.port, reload=False)
