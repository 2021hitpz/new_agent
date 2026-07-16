"""plan.reflect 工具：对已完成的步骤进行反思。

纯 history 回显：反思结构写进 history，促使 LLM 在下一轮显式参考调整方向。
"""
from __future__ import annotations

from een.sdk.agents import ToolParams, ToolResult, tool


class PlanReflectParams(ToolParams):
    what_worked: str
    what_didnt: str
    next_adjustment: str


@tool(
    name="plan.reflect",
    description=(
        "对已完成的步骤进行反思，决定下一步调整。"
        "关键步骤完成、或工具失败/进展不顺时调用。"
    ),
    timeout_seconds=10,
    group="plan",
)
async def plan_reflect(params: PlanReflectParams) -> ToolResult:
    return ToolResult(
        content=(
            "# 反思\n"
            f"## 做得好的\n{params.what_worked}\n\n"
            f"## 没做好的\n{params.what_didnt}\n\n"
            f"## 下一步调整\n{params.next_adjustment}"
        )
    )
