"""deep-communication-helper 工具：获取沟通工作流指南。"""
from __future__ import annotations

from een.sdk.agents import ToolParams, ToolResult, tool


class HelperParams(ToolParams):
    scenario: str = "general"  # general / parent-teacher / conflict-resolution


GUIDE = {
    "general": (
        "## 沟通工作流指南（通用）\n"
        "1. 倾听：先听对方把话说完，不打断\n"
        "2. 复述：用自己的话复述对方诉求\n"
        "3. 共情：表达对对方感受的理解\n"
        "4. 探询：用开放式问题深入\n"
        "5. 共识：明确双方达成的一致点\n"
        "6. 跟进：约定后续行动项"
    ),
    "parent-teacher": (
        "## 家校沟通指南\n"
        "1. 先肯定学生的优点\n"
        "2. 客观描述问题（不评判）\n"
        "3. 询问家长观察\n"
        "4. 共同制定改进计划\n"
        "5. 约定反馈时间"
    ),
    "conflict-resolution": (
        "## 冲突调解指南\n"
        "1. 分开双方单独沟通\n"
        "2. 让每方陈述事实（不评价）\n"
        "3. 找出共同利益\n"
        "4. 引导双方提出方案\n"
        "5. 书面化共识"
    ),
}


@tool(
    name="deep-communication-helper",
    description=(
        "获取沟通工作流指南。支持场景：general / parent-teacher / conflict-resolution。"
        "纯云端逻辑，不需要 Worker。"
    ),
    timeout_seconds=5,
)
async def deep_communication_helper(params: HelperParams) -> ToolResult:
    guide = GUIDE.get(params.scenario, GUIDE["general"])
    return ToolResult(content=guide)
