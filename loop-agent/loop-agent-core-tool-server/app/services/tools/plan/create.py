"""plan.create 工具：为复杂任务制定步骤计划。

纯 history 回显：工具不持有状态，只做结构化格式化。返回的 ToolResult.content
会作为 tool 消息写入 history（runner.py: _handle_tool_result），LLM 下一轮可见，
从而在对话历史中保留计划的"醒目标记"。
"""
from __future__ import annotations

from een.sdk.agents import ToolParams, ToolResult, tool


class PlanCreateParams(ToolParams):
    goal: str
    steps: list[str]


@tool(
    name="plan.create",
    description=(
        "为复杂任务制定步骤计划。多步任务开始前调用。"
        "返回的计划会留在对话历史中，后续可用 plan.update 标记进度、plan.reflect 反思。"
    ),
    timeout_seconds=10,
    group="plan",
)
async def plan_create(params: PlanCreateParams) -> ToolResult:
    lines = [f"# 计划目标：{params.goal}", ""]
    for i, s in enumerate(params.steps, 1):
        lines.append(f"{i}. [ ] {s}")
    lines.append("")
    lines.append(
        "_执行中用 plan.update 标记进度，关键节点用 plan.reflect 反思。_"
    )
    return ToolResult(content="\n".join(lines))
