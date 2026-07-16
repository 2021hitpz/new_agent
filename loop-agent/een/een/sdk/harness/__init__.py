"""Harness 框架：Hook 系统 + Trace + Eval + Replay + 观测 + 韧性。

这是 LoopAgent harness 形态工程的核心扩展点。所有 harness 能力通过注册 hook
接入 Agent Loop，无需回头改 runner.py。

5 个埋点：
- round_start: 每轮 LLM 调用开始
- llm_request: LLMRequest 构造后、可改写
- llm_stream: 每个流式事件
- tool_dispatch: 工具分发前
- round_end: 收尾前
"""
from __future__ import annotations

from .eval import EvalCase, EvalResult, run_eval_case, run_eval_suite
from .registry import (
    ALL_POINTS,
    LLM_REQUEST,
    LLM_STREAM,
    ROUND_END,
    ROUND_START,
    TOOL_DISPATCH,
    clear_hooks,
    fire_hooks,
    list_hooks,
    register_hook,
)
from .replay import ReplayProvider, load_trace_for_replay
from .types import (
    LLMRequestContext,
    LLMStreamEvent,
    RoundEndContext,
    RoundStartContext,
    ToolDispatchContext,
)

__all__ = [
    # 上下文类型
    "RoundStartContext",
    "LLMRequestContext",
    "LLMStreamEvent",
    "ToolDispatchContext",
    "RoundEndContext",
    # 注册表 API
    "register_hook",
    "clear_hooks",
    "list_hooks",
    "fire_hooks",
    # Hook 点常量
    "ROUND_START",
    "LLM_REQUEST",
    "LLM_STREAM",
    "TOOL_DISPATCH",
    "ROUND_END",
    "ALL_POINTS",
    # Replay
    "ReplayProvider",
    "load_trace_for_replay",
    # Eval
    "EvalCase",
    "EvalResult",
    "run_eval_case",
    "run_eval_suite",
]
