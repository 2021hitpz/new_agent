"""韧性模块：熔断器 + 重试配置 + 死信。

- 熔断器：round_end hook 维护失败计数，连续失败 N 次后打开熔断
- is_circuit_open(session_key): 检查是否熔断（30s 后自动半开）
- RetryConfig: tenacity 重试参数
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass

from .registry import register_hook
from .types import RoundEndContext

logger = logging.getLogger(__name__)

# 熔断器配置
CIRCUIT_FAILURE_THRESHOLD = 5
CIRCUIT_RESET_TIMEOUT = 30  # seconds


@dataclass
class RetryConfig:
    """tenacity 重试参数。"""

    max_retries: int = 3
    base_delay: float = 1.0
    max_delay: float = 30.0


@dataclass
class _CircuitState:
    """单个 session 的熔断器状态。"""

    failure_count: int = 0
    is_open: bool = False
    opened_at: float = 0.0


# {session_key -> _CircuitState}
_circuits: dict[str, _CircuitState] = {}


def install_resilience_hooks() -> None:
    """注册熔断器 hook。在 SM lifespan 中调用。

    如果 hook 已注册则跳过（避免重复注册）。
    """
    from .registry import list_hooks

    existing = list_hooks("round_end")
    if _on_round_end_check_circuit not in existing:
        register_hook("round_end", _on_round_end_check_circuit)
        logger.info("resilience hooks 已安装")


async def _on_round_end_check_circuit(ctx: RoundEndContext) -> None:
    """round_end hook：维护熔断器状态。

    有 error 时递增失败计数，达到阈值后打开熔断。
    无 error 时重置（成功恢复）。
    """
    state = _circuits.setdefault(ctx.session_key, _CircuitState())
    if ctx.error:
        state.failure_count += 1
        if (
            state.failure_count >= CIRCUIT_FAILURE_THRESHOLD
            and not state.is_open
        ):
            state.is_open = True
            state.opened_at = time.time()
            logger.warning(
                "熔断器打开 session=%s (连续失败 %d 次)",
                ctx.session_key,
                state.failure_count,
            )
    else:
        if state.is_open:
            logger.info("熔断器恢复 session=%s", ctx.session_key)
        state.failure_count = 0
        state.is_open = False


def is_circuit_open(session_key: str) -> bool:
    """检查 session 是否熔断。

    熔断后 30s 自动半开（允许下一次尝试）。
    """
    state = _circuits.get(session_key)
    if state is None or not state.is_open:
        return False
    # 检查是否到了半开时间
    if time.time() - state.opened_at > CIRCUIT_RESET_TIMEOUT:
        state.is_open = False
        state.failure_count = 0
        logger.info("熔断器半开（自动恢复）session=%s", session_key)
        return False
    return True


def reset_circuit(session_key: str) -> None:
    """手动重置 session 的熔断器（测试用）。"""
    if session_key in _circuits:
        del _circuits[session_key]
