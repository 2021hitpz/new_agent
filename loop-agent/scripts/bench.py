#!/usr/bin/env python3
"""CLI 批量运行 eval 套件，输出对比矩阵。

用法：
    PYTHONPATH=een:. python scripts/bench.py
    PYTHONPATH=een:. python scripts/bench.py --cases-dir eval/cases

从 eval/cases/*.yaml 加载 case，运行后输出对比矩阵。
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

import yaml

# 添加 een 到 path
_EEN_DIR = Path(__file__).parent.parent / "een"
if str(_EEN_DIR) not in sys.path:
    sys.path.insert(0, str(_EEN_DIR))

from een.sdk.harness import EvalCase, run_eval_suite  # noqa: E402


def load_cases(cases_dir: Path) -> list[EvalCase]:
    """从目录加载所有 YAML case。"""
    cases: list[EvalCase] = []
    for yaml_file in sorted(list(cases_dir.glob("*.yaml")) + list(cases_dir.glob("*.yml"))):
        data = yaml.safe_load(yaml_file.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            continue
        cases.append(
            EvalCase(
                name=data.get("name", yaml_file.stem),
                session_key=data.get("session_key", ""),
                expected_tool_calls=data.get("expected_tool_calls", []),
                expected_text_contains=data.get("expected_text_contains", []),
                max_rounds=data.get("max_rounds", 5),
                description=data.get("description", ""),
            )
        )
    return cases


def print_matrix(results: list) -> None:
    """输出对比矩阵。"""
    print()
    print("=" * 80)
    print(f"{'Case':<30} {'Status':<8} {'Rounds':<8} {'Duration':<12} {'Errors'}")
    print("=" * 80)
    for r in results:
        status = "PASS" if r.passed else "FAIL"
        errors = "; ".join(r.errors[:2]) if r.errors else "-"
        print(
            f"{r.case_name:<30} {status:<8} {r.rounds:<8} "
            f"{r.duration_ms}ms{'':<6} {errors}"
        )
    print("=" * 80)
    passed = sum(1 for r in results if r.passed)
    total = len(results)
    print(f"\n{passed}/{total} passed ({passed / total * 100:.0f}%)" if total else "\nNo cases")


async def main() -> None:
    parser = argparse.ArgumentParser(description="运行 eval 套件")
    parser.add_argument(
        "--cases-dir",
        default="eval/cases",
        help="eval case YAML 目录（默认: eval/cases）",
    )
    args = parser.parse_args()

    cases_dir = Path(args.cases_dir)
    if not cases_dir.exists():
        print(f"cases 目录不存在: {cases_dir}")
        sys.exit(1)

    cases = load_cases(cases_dir)
    if not cases:
        print(f"未找到 case 文件: {cases_dir}")
        sys.exit(1)

    print(f"加载了 {len(cases)} 个 eval case")
    results = await run_eval_suite(cases)
    print_matrix(results)

    # 非零退出码如果有失败
    if any(not r.passed for r in results):
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
