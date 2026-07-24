"""删除 / 清空审美画像（供 Agent 按用户口述调用）。"""
from __future__ import annotations

from een.sdk.agents import ToolParams, ToolResult, require_account_id, tool
from een.sdk.db import crud
from een.sdk.db.engine import db_session
from pydantic import Field


class ProfileDeleteParams(ToolParams):
    preference_id: int = Field(description="要删除的偏好行 id（来自 profile 列表）")


class ProfileClearParams(ToolParams):
    confirm: bool = Field(
        description="必须为 true 才执行清空，防止误调用"
    )


@tool(
    name="photography.profile_delete",
    description=(
        "删除用户审美画像中的单条偏好。"
        "仅在用户明确要求忘掉某条偏好时调用。"
    ),
    timeout_seconds=15,
    group="photography",
)
async def photography_profile_delete(params: ProfileDeleteParams) -> ToolResult:
    account_id = await require_account_id()
    async with db_session() as db:
        ok = await crud.delete_aesthetic_preference(
            db, account_id, params.preference_id
        )
    if not ok:
        return ToolResult(content=f"未找到偏好 id={params.preference_id}", is_error=True)
    return ToolResult(content=f"已删除偏好 id={params.preference_id}")


@tool(
    name="photography.profile_clear",
    description=(
        "清空当前账号全部审美画像。"
        "仅在用户明确要求清空/重置审美记忆时调用，且 confirm 必须为 true。"
    ),
    timeout_seconds=15,
    group="photography",
)
async def photography_profile_clear(params: ProfileClearParams) -> ToolResult:
    if not params.confirm:
        return ToolResult(content="未确认，已取消清空", is_error=True)
    account_id = await require_account_id()
    async with db_session() as db:
        n = await crud.clear_aesthetic_preferences(db, account_id)
    return ToolResult(content=f"已清空审美画像，删除 {n} 条")
