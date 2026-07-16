"""Hook 注册表 + 分发器。

设计决策：
- 同步顺序分发：按注册顺序 await 每个 hook，保证 trace recorder 先于 audit。
- 异常隔离：每个 hook try/except，异常只 log 不抛，不影响 Agent Loop。
- LLMRequestContext 可改写：fire_hooks 返回 ctx，调用方使用返回值。
"""
from __future__ import annotations

import logging
from collections.abc import Callable, Coroutine
from typing import Any, TypeVar

logger = logging.getLogger(__name__)

# Hook 点类型
HookPoint = str
ROUND_START = "round_start"
LLM_REQUEST = "llm_request"
LLM_STREAM = "llm_stream"
TOOL_DISPATCH = "tool_dispatch"
ROUND_END = "round_end"

ALL_POINTS = (
    ROUND_START,
    LLM_REQUEST,
    LLM_STREAM,
    TOOL_DISPATCH,
    ROUND_END,
)

# hook 函数签名：async def fn(ctx) -> ctx | None
HookFn = Callable[[Any], Coroutine[Any, Any, Any]]

T = TypeVar("T")

# 全局 hook 注册表：{point: [fn1, fn2, ...]}
_hooks: dict[str, list[HookFn]] = {p: [] for p in ALL_POINTS}


def register_hook(point: HookPoint, fn: HookFn) -> None:
    """注册一个 hook 到指定埋点。

    hook 函数签名：async def fn(ctx) -> ctx | None
    返回 None 时保留原 ctx；返回非 None 时用返回值替换 ctx。
    """
    if point not in _hooks:
        raise ValueError(f"未知 hook 点: {point}，可用: {ALL_POINTS}")
    _hooks[point].append(fn)


def clear_hooks(point: HookPoint | None = None) -> None:
    """清除 hook。point=None 清除所有；指定 point 清除该点。"""
    if point is None:
        for p in ALL_POINTS:
            _hooks[p].clear()
    else:
        if point in _hooks:
            _hooks[point].clear()


def list_hooks(point: HookPoint) -> list[HookFn]:
    """返回指定埋点的 hook 列表（只读视图）。"""
    return list(_hooks.get(point, []))


async def fire_hooks(point: HookPoint, ctx: T) -> T:
    """顺序分发所有注册的 hook。

    每个 hook try/except 隔离：异常只 log 不抛。
    hook 返回非 None 时用返回值替换 ctx（用于 LLMRequestContext 改写）。
    """
    fns = _hooks.get(point, [])
    for fn in fns:
        try:
            result = await fn(ctx)
            if result is not None:
                ctx = result
        except Exception as e:
            logger.exception("hook %s 执行异常（已隔离）: %s", point, e)
    return ctx
