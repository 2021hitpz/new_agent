"""@tool 装饰器 + 全局 ToolRegistry。

用法：
    @tool(name="read", description="读取文件", required_env=[])
    class ReadParams(ToolParams):
        path: str
        offset: int = 0
        limit: int = 2000

    async def read(params: ReadParams) -> ToolResult:
        ...

装饰器会：
- 注册 (name, ToolEntry) 到全局 _tool_registry
- 自动从函数签名或显式 Pydantic 类提取 parameters JSON Schema
"""
from __future__ import annotations

import inspect
from collections.abc import Awaitable, Callable
from typing import Any

from .models import ToolEntry, ToolParams, ToolResult

_tool_registry: dict[str, ToolEntry] = {}
_tool_groups: dict[str, list[str]] = {}  # group_name → [child_tool_names]


def _pydantic_to_json_schema(name: str, cls: type) -> dict[str, Any]:
    """从 Pydantic 类生成 JSON Schema。"""
    if not (inspect.isclass(cls) and issubclass(cls, ToolParams)):
        # 简单 fallback：空 schema
        return {"type": "object", "properties": {}, "required": []}
    schema = cls.model_json_schema()
    # 清理掉 Pydantic 默认的 title
    schema.pop("title", None)
    if "properties" in schema:
        for prop in schema["properties"].values():
            if isinstance(prop, dict):
                prop.pop("title", None)
    return schema


def tool(
    name: str,
    description: str,
    timeout_seconds: int = 120,
    required_env: list[str] | None = None,
    optional_env: list[str] | None = None,
    group: str | None = None,
) -> Callable[[Callable[..., Awaitable[ToolResult]]], Callable[..., Awaitable[ToolResult]]]:
    """@tool 装饰器。

    Args:
        name: 工具名（如 "read", "memory.write"）
        description: 工具描述
        timeout_seconds: 超时秒数
        required_env: 必需的环境变量名列表
        optional_env: 可选的环境变量名列表
        group: 如果此工具属于某个 group（如 "memory.write" 属于 "memory"），填 group 名
    """
    def decorator(
        func: Callable[..., Awaitable[ToolResult]],
    ) -> Callable[..., Awaitable[ToolResult]]:
        # 用 eval_str=True 解析字符串注解（PEP 563）
        sig = inspect.signature(func, eval_str=True)
        # 取第一个参数的 annotation（应为 ToolParams 子类）
        params_cls: type | None = None
        for p in sig.parameters.values():
            if p.name in ("params", "ctx"):
                ann = p.annotation
                if ann is inspect.Parameter.empty and p.default is not None:
                    ann = type(p.default)
                if inspect.isclass(ann) and issubclass(ann, ToolParams):
                    params_cls = ann
                    break
        json_schema = (
            _pydantic_to_json_schema(name, params_cls)
            if params_cls is not None
            else {"type": "object", "properties": {}, "required": []}
        )
        entry = ToolEntry(
            name=name,
            description=description,
            parameters=json_schema,
            timeout_seconds=timeout_seconds,
            required_env=required_env or [],
            optional_env=optional_env or [],
            group_key=group,
            handler=func,
            params_cls=params_cls,
        )
        _tool_registry[name] = entry
        if group:
            _tool_groups.setdefault(group, [])
            if name not in _tool_groups[group]:
                _tool_groups[group].append(name)
        return func

    return decorator


def register_tool_group(
    group_name: str,
    description: str,
    children: list[str],
) -> ToolEntry:
    """显式注册一个工具组（作为 group 类型的 ToolEntry）。"""
    from .models import ToolGroup

    g = ToolGroup(name=group_name, description=description, children=children)
    entry = g.to_tool_entry()
    _tool_registry[group_name] = entry
    _tool_groups[group_name] = list(children)
    return entry


def get_registered_tools() -> dict[str, ToolEntry]:
    return dict(_tool_registry)


def get_tool_entry(name: str) -> ToolEntry | None:
    return _tool_registry.get(name)


def get_tool_groups() -> dict[str, list[str]]:
    return dict(_tool_groups)
