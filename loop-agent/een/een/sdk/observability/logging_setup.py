"""结构化日志配置（structlog）。

支持 LOG_FORMAT=json|text 环境变量切换。
json 模式输出结构化 JSON 日志（生产），text 模式输出可读文本（开发）。
"""
from __future__ import annotations

import logging
import os
import sys

import structlog


def setup_json_logging(service_name: str) -> None:
    """配置 structlog 结构化日志。

    Args:
        service_name: 服务名（注入到每条日志的 service 字段）
    """
    log_format = os.environ.get("LOG_FORMAT", "text").lower()

    # 共享 context processor
    shared_processors = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        _add_service_name(service_name),
    ]

    if log_format == "json":
        processors = shared_processors + [
            structlog.processors.JSONRenderer(ensure_ascii=False),
        ]
    else:
        processors = shared_processors + [
            structlog.dev.ConsoleRenderer(colors=True),
        ]

    structlog.configure(
        processors=processors,
        wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
        logger_factory=structlog.PrintLoggerFactory(file=sys.stderr),
        cache_logger_on_first_use=True,
    )

    # 配置标准库 logging 也走 structlog
    logging.basicConfig(
        level=logging.INFO,
        format="%(message)s",
        stream=sys.stderr,
        force=True,
    )


def _add_service_name(service_name: str):
    """structlog processor：注入 service 字段。"""

    def processor(logger, method_name, event_dict):
        event_dict["service"] = service_name
        return event_dict

    return processor
