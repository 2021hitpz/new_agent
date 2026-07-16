"""可观测性模块：结构化日志 + Prometheus 指标 + 健康检查。"""
from __future__ import annotations

from .endpoints import add_observability_endpoints
from .logging_setup import setup_json_logging
from .metrics import (
    METRICS_REGISTRY,
    generate_metrics,
    install_metrics_hooks,
)

__all__ = [
    "setup_json_logging",
    "add_observability_endpoints",
    "install_metrics_hooks",
    "generate_metrics",
    "METRICS_REGISTRY",
]
