"""可复用的可观测性端点：/readyz + /metrics。

任何 FastAPI 服务都可调用 add_observability_endpoints(app) 添加这两个端点。
"""
from __future__ import annotations

import logging

from fastapi import FastAPI, Response

from .metrics import generate_metrics

logger = logging.getLogger(__name__)


def add_observability_endpoints(app: FastAPI) -> None:
    """为 FastAPI app 添加 /readyz 和 /metrics 端点。

    /readyz: 检查 DB + Redis 连通性（如果已初始化）
    /metrics: Prometheus exposition 格式
    """

    @app.get("/readyz")
    async def readyz() -> dict:
        """健康检查：验证 DB 和 Redis 连通性。"""
        checks: dict[str, str] = {}

        # 检查 DB
        try:
            from een.sdk.db.engine import engine

            eng = engine()
            from sqlalchemy import text

            async with eng.connect() as conn:
                await conn.execute(text("SELECT 1"))
            checks["db"] = "ok"
        except RuntimeError:
            checks["db"] = "not_initialized"
        except Exception as e:
            checks["db"] = f"error: {e}"

        # 检查 Redis
        try:
            from een.sdk.redis_client.client import get_redis

            rc = get_redis()
            await rc.raw.ping()
            checks["redis"] = "ok"
        except RuntimeError:
            checks["redis"] = "not_initialized"
        except Exception as e:
            checks["redis"] = f"error: {e}"

        all_ok = all(v == "ok" or v == "not_initialized" for v in checks.values())
        return {"status": "ok" if all_ok else "degraded", "checks": checks}

    @app.get("/metrics")
    async def metrics() -> Response:
        """Prometheus exposition 格式指标。"""
        return Response(
            content=generate_metrics(),
            media_type="text/plain; version=0.0.4; charset=utf-8",
        )
