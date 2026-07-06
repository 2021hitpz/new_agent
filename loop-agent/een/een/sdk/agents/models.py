"""工具 SDK 用到的 Pydantic 模型。"""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class ToolParams(BaseModel):
    """所有工具的入参基类。

    具体工具继承此类定义参数。`session_key` / `worker_url` 等运行时上下文不通过
    入参传递，而是通过 `SessionRequestContext` (contextvar) 获取。
    """

    model_config = {"arbitrary_types_allowed": True}


class ToolResult(BaseModel):
    """工具执行结果。"""

    content: str  # LLM 看到的字符串
    is_error: bool = False
    extra: dict[str, Any] | None = None
    # 图片附件，结构与前端 ImageAttachment 对齐：
    # {type:"image", data:"data:image/png;base64,...", mime_type}
    # 会随 tool-result 回传落库到 tool 消息的 attachments_json
    attachments: list[dict[str, Any]] | None = None


class ToolEntry(BaseModel):
    """单个工具的元信息。"""

    name: str
    description: str
    parameters: dict[str, Any]  # JSON Schema
    timeout_seconds: int = 120
    required_env: list[str] = []
    optional_env: list[str] = []
    tool_type: str = "tool"  # tool / group
    group_key: str | None = None
    handler: Any = None  # 实际函数（不序列化）
    params_cls: Any = None  # ToolParams 子类（不序列化）

    model_config = {"arbitrary_types_allowed": True}


class ToolGroup(BaseModel):
    """工具组：折叠时暴露一个 group 工具，展开后暴露子工具。"""

    name: str
    description: str
    children: list[str] = []  # 子工具名

    def to_tool_entry(self) -> ToolEntry:
        """作为 group 工具暴露给 LLM 时的 entry。"""
        return ToolEntry(
            name=self.name,
            description=(
                f"[Tool Group] {self.description}. "
                f"调用此工具将展开以下子工具：{', '.join(self.children)}"
            ),
            parameters={
                "type": "object",
                "properties": {
                    "command": {
                        "type": "string",
                        "description": "expand (展开) 或 collapse (折叠)",
                    }
                },
                "required": ["command"],
            },
            tool_type="group",
            group_key=self.name,
        )
