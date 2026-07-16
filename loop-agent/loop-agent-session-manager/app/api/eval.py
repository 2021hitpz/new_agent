"""Eval API —— 运行 eval case 和列出可用 case。"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml
from een.sdk.harness import EvalCase, run_eval_case, run_eval_suite
from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter(prefix="/api/v1")


class EvalRunReq(BaseModel):
    """运行单个 eval case 的请求。"""

    session_key: str
    name: str = "inline"
    expected_tool_calls: list[str] = []
    expected_text_contains: list[str] = []
    max_rounds: int = 5


class EvalSuiteReq(BaseModel):
    """运行 eval 套件的请求。"""

    cases: list[EvalRunReq]


@router.post("/eval/run")
async def run_eval(req: EvalRunReq) -> dict[str, Any]:
    """运行单个 eval case。"""
    case = EvalCase(
        name=req.name,
        session_key=req.session_key,
        expected_tool_calls=req.expected_tool_calls,
        expected_text_contains=req.expected_text_contains,
        max_rounds=req.max_rounds,
    )
    result = await run_eval_case(case)
    return {
        "case_name": result.case_name,
        "passed": result.passed,
        "rounds": result.rounds,
        "actual_tool_calls": result.actual_tool_calls,
        "actual_text": result.actual_text[:500],
        "errors": result.errors,
        "duration_ms": result.duration_ms,
    }


@router.post("/eval/suite")
async def run_suite(req: EvalSuiteReq) -> dict[str, Any]:
    """运行 eval 套件。"""
    cases = [
        EvalCase(
            name=c.name,
            session_key=c.session_key,
            expected_tool_calls=c.expected_tool_calls,
            expected_text_contains=c.expected_text_contains,
            max_rounds=c.max_rounds,
        )
        for c in req.cases
    ]
    results = await run_eval_suite(cases)
    return {
        "total": len(results),
        "passed": sum(1 for r in results if r.passed),
        "failed": sum(1 for r in results if not r.passed),
        "results": [
            {
                "case_name": r.case_name,
                "passed": r.passed,
                "rounds": r.rounds,
                "errors": r.errors,
                "duration_ms": r.duration_ms,
            }
            for r in results
        ],
    }


@router.get("/eval/cases")
async def list_cases() -> dict[str, Any]:
    """列出 eval/cases/ 目录下的 YAML case 文件。"""
    cases_dir = Path(os.environ.get("EVAL_CASES_DIR", "eval/cases"))
    if not cases_dir.exists():
        return {"cases": []}
    cases: list[dict[str, Any]] = []
    for yaml_file in sorted(cases_dir.glob("*.yaml")) + sorted(cases_dir.glob("*.yml")):
        try:
            data = yaml.safe_load(yaml_file.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                cases.append({"file": yaml_file.name, **data})
        except Exception:
            continue
    return {"cases": cases}
