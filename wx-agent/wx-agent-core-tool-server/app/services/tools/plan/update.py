"""plan.update 工具：更新计划步骤状态。

纯 history 回显：每次调用把进度快照写进 history，LLM 据此维护计划的完整视图。
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

from een.sdk.agents import tool, ToolParams, ToolResult


class StepUpdate(BaseModel):
    index: int  # 步骤序号（从 1 开始，与 plan.create 输出对应）
    status: Literal["in_progress", "done", "failed", "skipped"]
    note: str | None = None


class PlanUpdateParams(ToolParams):
    updates: list[StepUpdate]


@tool(
    name="plan.update",
    description=(
        "更新计划步骤状态。每完成/失败一步后调用，"
        "把进度写回对话历史以便回看。index 与 plan.create 的步骤序号对应。"
    ),
    timeout_seconds=10,
    group="plan",
)
async def plan_update(params: PlanUpdateParams) -> ToolResult:
    marks = {
        "in_progress": "~",
        "done": "x",
        "failed": "!",
        "skipped": "-",
    }
    lines = ["# 进度更新"]
    for u in params.updates:
        m = marks.get(u.status, " ")
        line = f"步骤 {u.index} [{m}] {u.status}"
        if u.note:
            line += f" — {u.note}"
        lines.append(line)
    return ToolResult(content="\n".join(lines))
