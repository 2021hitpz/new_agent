"""Eval 框架：基于 trace 数据评估 Agent 表现。

EvalCase 定义预期（期望的工具调用、期望的文本、最大轮次），
run_eval_case 加载 session 的 trace 并断言。
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field

from een.sdk.db import crud
from een.sdk.db.engine import db_session

logger = logging.getLogger(__name__)


@dataclass
class EvalCase:
    """单个 eval 测试用例。"""

    name: str
    session_key: str
    expected_tool_calls: list[str] = field(default_factory=list)
    """期望被调用的工具名（子集匹配，顺序不敏感）"""
    expected_text_contains: list[str] = field(default_factory=list)
    """期望 assistant 回复中包含的文本片段"""
    max_rounds: int = 5
    """最大允许轮次"""
    description: str = ""


@dataclass
class EvalResult:
    """单个 eval case 的结果。"""

    case_name: str
    passed: bool
    rounds: int
    actual_tool_calls: list[str] = field(default_factory=list)
    actual_text: str = ""
    errors: list[str] = field(default_factory=list)
    duration_ms: int = 0


async def run_eval_case(case: EvalCase) -> EvalResult:
    """运行单个 eval case：加载 trace 并断言预期。

    评估逻辑：
    1. 加载 session 的所有 trace
    2. 提取实际工具调用和 assistant 文本
    3. 检查 expected_tool_calls（子集匹配）
    4. 检查 expected_text_contains
    5. 检查 max_rounds
    """
    errors: list[str] = []

    async with db_session() as db:
        traces = await crud.list_traces_by_session(db, case.session_key, limit=10000)

    actual_tool_calls: list[str] = []
    actual_text_parts: list[str] = []
    total_duration = 0

    for t in traces:
        total_duration += t.duration_ms
        # 提取工具调用
        if t.tool_calls_json:
            try:
                tc_list = json.loads(t.tool_calls_json)
                for tc in tc_list:
                    fn = tc.get("function", {})
                    actual_tool_calls.append(fn.get("name", ""))
            except json.JSONDecodeError:
                pass
        # 提取 assistant 文本（从 response_events 中）
        if t.response_events_json:
            try:
                events = json.loads(t.response_events_json)
                for ev in events:
                    if ev.get("type") == "text_delta" and ev.get("content"):
                        actual_text_parts.append(ev["content"])
            except json.JSONDecodeError:
                pass
        # 检查错误
        if t.error:
            errors.append(f"round {t.round_index} error: {t.error}")

    actual_text = "".join(actual_text_parts)

    # 检查 expected_tool_calls（子集匹配）
    for expected in case.expected_tool_calls:
        if expected not in actual_tool_calls:
            errors.append(f"expected tool call '{expected}' not found in {actual_tool_calls}")

    # 检查 expected_text_contains
    for expected_text in case.expected_text_contains:
        if expected_text not in actual_text:
            errors.append(f"expected text '{expected_text}' not found in response")

    # 检查 max_rounds
    if len(traces) > case.max_rounds:
        errors.append(f"rounds {len(traces)} exceeds max {case.max_rounds}")

    return EvalResult(
        case_name=case.name,
        passed=len(errors) == 0,
        rounds=len(traces),
        actual_tool_calls=actual_tool_calls,
        actual_text=actual_text,
        errors=errors,
        duration_ms=total_duration,
    )


async def run_eval_suite(cases: list[EvalCase]) -> list[EvalResult]:
    """运行 eval 套件，返回所有结果。"""
    results: list[EvalResult] = []
    for case in cases:
        result = await run_eval_case(case)
        logger.info(
            "eval case '%s': %s (%d rounds, %dms)",
            case.name,
            "PASS" if result.passed else "FAIL",
            result.rounds,
            result.duration_ms,
        )
        results.append(result)
    return results
