"""ToolGroupExpander — 工具组展开/折叠状态机。

行为：
- 初始状态：所有 group 折叠（expanded=False, remaining=0），LLM 只看到 group 工具
- LLM 调用 group 工具 → 展开该 group（expanded=True, remaining=5）→ 下一轮 LLM 看到子工具
- 每次新 LLM 轮次 → tick_expansions()：所有 expanded group 的 remaining 减 1
- remaining=0 → 自动折叠（expanded=False）
- LLM 调用子工具 → 刷新其所在 group 的 remaining=5（自动展开+续命）

存储：session_tool_expansions 表（跨 pod 一致）。
"""
from __future__ import annotations

from typing import Sequence

from ..db.crud import list_expansions, upsert_expansion
from ..db.engine import db_session
from .tool import get_tool_groups, get_tool_entry


DEFAULT_EXPAND_ROUNDS = 5


def _group_key_of(tool_name: str) -> str | None:
    """从工具名提取 group key。例：'memory.write' → 'memory'。"""
    if "." not in tool_name:
        return None
    prefix = tool_name.split(".", 1)[0]
    groups = get_tool_groups()
    if prefix in groups:
        return prefix
    # 也可能是 group 本身（如 'memory'）
    entry = get_tool_entry(tool_name)
    if entry is not None and entry.tool_type == "group":
        return tool_name
    return prefix if prefix in groups else None


class ToolGroupExpander:
    """工具组展开/折叠状态机。"""

    async def init_expansions(self, session_key: str) -> None:
        """确保 DB 中有所有 group 的行。"""
        groups = get_tool_groups()
        async with db_session() as db:
            existing = await list_expansions(db, session_key)
            existing_keys = {r.group_key for r in existing}
            for gname in groups:
                if gname not in existing_keys:
                    await upsert_expansion(
                        db, session_key, gname, False, 0
                    )

    async def load(self, session_key: str) -> dict[str, tuple[bool, int]]:
        """返回 {group_key: (expanded, remaining)}。"""
        async with db_session() as db:
            rows = await list_expansions(db, session_key)
        return {r.group_key: (r.expanded, r.expand_rounds_remaining) for r in rows}

    def filter(
        self,
        all_tool_names: list[str],
        expansion_state: dict[str, tuple[bool, int]],
    ) -> list[str]:
        """根据展开状态过滤可见工具集。

        - 折叠的 group：保留 group 工具本身，隐藏其子工具
        - 展开的 group：保留子工具，隐藏 group 占位符
        - 非组工具：始终保留
        """
        groups = get_tool_groups()
        visible: list[str] = []
        # 先确定哪些 group 是展开的
        expanded_groups: set[str] = {
            gname
            for gname, (expanded, _) in expansion_state.items()
            if expanded
        }
        for name in all_tool_names:
            entry = get_tool_entry(name)
            if entry is None:
                # 未在本地注册，但 DB 中有（如其他 tool-server 的工具），保留
                visible.append(name)
                continue
            if entry.tool_type == "group":
                # group 工具：仅当未展开时保留
                if name not in expanded_groups:
                    visible.append(name)
                continue
            # 普通工具：检查是否属于某 group 且该 group 已展开
            gkey = entry.group_key or _group_key_of(name)
            if gkey and gkey in groups:
                # 是子工具
                if gkey in expanded_groups:
                    visible.append(name)
                # 否则隐藏
            else:
                visible.append(name)
        return visible

    async def expand(self, session_key: str, group_key: str) -> None:
        """展开某 group，重置 remaining=5。"""
        async with db_session() as db:
            await upsert_expansion(
                db, session_key, group_key, True, DEFAULT_EXPAND_ROUNDS
            )

    async def collapse(self, session_key: str, group_key: str) -> None:
        async with db_session() as db:
            await upsert_expansion(db, session_key, group_key, False, 0)

    async def refresh_on_child_use(
        self, session_key: str, tool_name: str
    ) -> None:
        """LLM 调用子工具时，刷新其所在 group 的 remaining=5。"""
        gkey = _group_key_of(tool_name)
        if gkey is None:
            return
        await self.expand(session_key, gkey)

    async def tick(self, session_key: str) -> None:
        """每个 LLM 轮次开始时调用：所有 expanded group 的 remaining 减 1。"""
        async with db_session() as db:
            rows = await list_expansions(db, session_key)
            for r in rows:
                if r.expanded and r.expand_rounds_remaining > 0:
                    new_remaining = r.expand_rounds_remaining - 1
                    if new_remaining <= 0:
                        await upsert_expansion(
                            db, session_key, r.group_key, False, 0
                        )
                    else:
                        await upsert_expansion(
                            db, session_key, r.group_key, True, new_remaining
                        )


expander = ToolGroupExpander()
