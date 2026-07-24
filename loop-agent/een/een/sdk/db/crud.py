"""通用 CRUD + 特定查询。

特别实现：
- drain_all_pending(): 原子消费所有 pending 消息
- load_history(): 基于 cutoff_seq 加载历史（compaction-aware）
- next_seq(): 生成 session 内单调递增的 seq
"""
from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from .models import (
    AccountEnvVarRow,
    AccountRow,
    AestheticPreferenceRow,
    BackgroundTaskRow,
    MessageRow,
    PendingMessageRow,
    PhotographyFeedbackRow,
    SessionEnvVarRow,
    SessionRow,
    SessionToolExpansionRow,
    SessionToolRow,
    SystemPromptBlockRow,
    ToolRegistryRow,
    ToolServerRow,
    TraceRow,
    WorkerRow,
)


# ──────────────── Account ────────────────
async def create_account(
    db: AsyncSession,
    name: str,
    default_worker_url: str | None = None,
    default_model: str | None = None,
    extra_config: dict[str, Any] | None = None,
) -> AccountRow:
    row = AccountRow(
        name=name,
        default_worker_url=default_worker_url,
        default_model=default_model,
        extra_config_json=json.dumps(extra_config) if extra_config else None,
    )
    db.add(row)
    await db.flush()
    return row


async def get_account(db: AsyncSession, account_id: int) -> AccountRow | None:
    return await db.get(AccountRow, account_id)


async def list_accounts(db: AsyncSession) -> Sequence[AccountRow]:
    res = await db.execute(
        select(AccountRow).where(AccountRow.is_deleted == False)  # noqa: E712
    )
    return res.scalars().all()


async def set_account_env(
    db: AsyncSession, account_id: int, name: str, value: str
) -> AccountEnvVarRow:
    res = await db.execute(
        select(AccountEnvVarRow).where(
            AccountEnvVarRow.account_id == account_id,
            AccountEnvVarRow.name == name,
        )
    )
    row = res.scalar_one_or_none()
    if row is None:
        row = AccountEnvVarRow(account_id=account_id, name=name, value=value)
        db.add(row)
    else:
        row.value = value
    await db.flush()
    return row


async def get_account_env_vars(
    db: AsyncSession, account_id: int
) -> dict[str, str]:
    res = await db.execute(
        select(AccountEnvVarRow).where(AccountEnvVarRow.account_id == account_id)
    )
    return {row.name: row.value for row in res.scalars()}


async def list_account_sessions(
    db: AsyncSession, account_id: int
) -> Sequence[SessionRow]:
    res = await db.execute(
        select(SessionRow).where(
            SessionRow.account_id == account_id,
            SessionRow.is_deleted == False,  # noqa: E712
        )
    )
    return res.scalars().all()


# ──────────────── Photography Preference Memory ────────────────

_VALID_SCENES = frozenset(
    {"portrait", "street", "landscape", "travel", "food", "other", "global"}
)
_STALE_DAYS = 90
_STALE_CONFIDENCE = 0.3


def normalize_scene(scene: str | None) -> str:
    s = (scene or "global").strip().lower()
    return s if s in _VALID_SCENES else "other"


def preference_sort_key(row: AestheticPreferenceRow) -> tuple:
    """读时轻量衰减：低置信且长期未更新的偏好排在后面。"""
    stale = 0
    if (
        row.confidence < _STALE_CONFIDENCE
        and row.updated_at
        and datetime.now() - row.updated_at > timedelta(days=_STALE_DAYS)
    ):
        stale = 1
    return (
        stale,
        -row.confidence,
        -abs(row.score),
        row.scene,
        row.dimension,
    )


async def list_aesthetic_preferences(
    db: AsyncSession,
    account_id: int,
    scene: str | None = None,
) -> list[AestheticPreferenceRow]:
    """按可信度和偏好强度返回账号的审美画像；可选按 scene 过滤。"""
    stmt = select(AestheticPreferenceRow).where(
        AestheticPreferenceRow.account_id == account_id
    )
    if scene is not None:
        stmt = stmt.where(AestheticPreferenceRow.scene == normalize_scene(scene))
    res = await db.execute(stmt)
    rows = list(res.scalars().all())
    rows.sort(key=preference_sort_key)
    return rows


async def get_aesthetic_preference(
    db: AsyncSession, account_id: int, pref_id: int
) -> AestheticPreferenceRow | None:
    row = await db.get(AestheticPreferenceRow, pref_id)
    if row is None or row.account_id != account_id:
        return None
    return row


async def update_aesthetic_preference(
    db: AsyncSession,
    account_id: int,
    pref_id: int,
    *,
    score: float | None = None,
    value: str | None = None,
    scene: str | None = None,
    last_reason: str | None = None,
) -> AestheticPreferenceRow | None:
    row = await get_aesthetic_preference(db, account_id, pref_id)
    if row is None:
        return None
    if score is not None:
        row.score = max(-1.0, min(1.0, float(score)))
        row.confidence = max(row.confidence, 0.8)
        row.evidence_weight = max(row.evidence_weight, 3.2)
        row.evidence_count = max(row.evidence_count, 1)
    if value is not None:
        row.value = str(value).strip().lower()[:128]
    if scene is not None:
        row.scene = normalize_scene(scene)
    if last_reason is not None:
        row.last_reason = last_reason[:1000]
    row.updated_at = datetime.now()
    await db.flush()
    return row


async def delete_aesthetic_preference(
    db: AsyncSession, account_id: int, pref_id: int
) -> bool:
    row = await get_aesthetic_preference(db, account_id, pref_id)
    if row is None:
        return False
    await db.delete(row)
    await db.flush()
    return True


async def clear_aesthetic_preferences(db: AsyncSession, account_id: int) -> int:
    res = await db.execute(
        delete(AestheticPreferenceRow).where(
            AestheticPreferenceRow.account_id == account_id
        )
    )
    await db.flush()
    return int(res.rowcount or 0)


async def list_photography_feedback(
    db: AsyncSession, account_id: int, limit: int = 20
) -> Sequence[PhotographyFeedbackRow]:
    res = await db.execute(
        select(PhotographyFeedbackRow)
        .where(PhotographyFeedbackRow.account_id == account_id)
        .order_by(PhotographyFeedbackRow.created_at.desc())
        .limit(limit)
    )
    return res.scalars().all()


async def record_photography_event(
    db: AsyncSession,
    *,
    account_id: int,
    session_key: str,
    feedback_text: str,
    selection_context: dict[str, Any] | None = None,
    signals: list[dict[str, Any]] | None = None,
) -> PhotographyFeedbackRow:
    """仅写入反馈事件，不聚合画像（用于选片快照等）。"""
    event = PhotographyFeedbackRow(
        account_id=account_id,
        session_key=session_key,
        feedback_text=feedback_text,
        selection_context_json=(
            json.dumps(selection_context, ensure_ascii=False)
            if selection_context
            else None
        ),
        signals_json=json.dumps(signals or [], ensure_ascii=False),
    )
    db.add(event)
    await db.flush()
    return event


async def get_session_attachment_by_stable_id(
    db: AsyncSession, session_key: str, stable_id: str
) -> dict[str, Any] | None:
    """在会话 user 消息附件中按稳定 ID 查找图片。"""
    res = await db.execute(
        select(MessageRow)
        .where(
            MessageRow.session_key == session_key,
            MessageRow.role == "user",
            MessageRow.attachments_json.isnot(None),
        )
        .order_by(MessageRow.seq.desc())
    )
    for msg in res.scalars().all():
        try:
            atts = json.loads(msg.attachments_json or "[]")
        except json.JSONDecodeError:
            continue
        for a in atts:
            if a.get("type") == "image" and a.get("id") == stable_id and a.get("data"):
                return a
    return None


async def record_photography_feedback(
    db: AsyncSession,
    *,
    account_id: int,
    session_key: str,
    feedback_text: str,
    signals: list[dict[str, Any]],
    selection_context: dict[str, Any] | None = None,
) -> tuple[PhotographyFeedbackRow, list[AestheticPreferenceRow]]:
    """保存反馈事件，并以证据权重聚合画像。

    signal 字段：dimension、value、sentiment(-1..1)、confidence(0..1)、
    source(explicit/inferred/correction)、reason、可选 scene。
    correction 会重置对应偏好项，避免旧证据压住用户最新的明确纠正。
    """
    context_scene = normalize_scene(
        (selection_context or {}).get("scene") if selection_context else None
    )
    event = PhotographyFeedbackRow(
        account_id=account_id,
        session_key=session_key,
        feedback_text=feedback_text,
        selection_context_json=(
            json.dumps(selection_context, ensure_ascii=False)
            if selection_context
            else None
        ),
        signals_json=json.dumps(signals, ensure_ascii=False),
    )
    db.add(event)
    updated: list[AestheticPreferenceRow] = []
    source_weights = {"inferred": 0.5, "explicit": 2.0, "correction": 4.0}

    for signal in signals:
        dimension = str(signal["dimension"]).strip().lower()[:64]
        value = str(signal["value"]).strip().lower()[:128]
        if not dimension or not value:
            continue
        scene = normalize_scene(signal.get("scene") or context_scene)
        sentiment = max(-1.0, min(1.0, float(signal["sentiment"])))
        confidence = max(0.0, min(1.0, float(signal["confidence"])))
        source = str(signal.get("source", "inferred")).lower()
        weight = confidence * source_weights.get(source, 0.5)

        res = await db.execute(
            select(AestheticPreferenceRow).where(
                AestheticPreferenceRow.account_id == account_id,
                AestheticPreferenceRow.scene == scene,
                AestheticPreferenceRow.dimension == dimension,
                AestheticPreferenceRow.value == value,
            )
        )
        row = res.scalar_one_or_none()
        if row is None:
            row = AestheticPreferenceRow(
                account_id=account_id,
                scene=scene,
                dimension=dimension,
                value=value,
                score=0.0,
                confidence=0.0,
                evidence_weight=0.0,
                evidence_count=0,
            )
            db.add(row)

        if source == "correction":
            row.score = sentiment
            row.evidence_weight = weight
            row.evidence_count = 1
        else:
            total_weight = row.evidence_weight + weight
            if total_weight > 0:
                row.score = (
                    row.score * row.evidence_weight + sentiment * weight
                ) / total_weight
            row.evidence_weight = total_weight
            row.evidence_count += 1
        row.confidence = min(1.0, row.evidence_weight / 4.0)
        row.last_reason = str(signal.get("reason", feedback_text))[:1000]
        row.updated_at = datetime.now()
        updated.append(row)

    await db.flush()
    return event, updated


# ──────────────── Session ────────────────
async def create_session(
    db: AsyncSession,
    key: str,
    account_id: int,
    worker_url: str | None = None,
    model_config: dict[str, Any] | None = None,
    name: str | None = None,
) -> SessionRow:
    row = SessionRow(
        key=key,
        account_id=account_id,
        worker_url=worker_url,
        model_config_json=json.dumps(model_config) if model_config else None,
        name=name,
    )
    db.add(row)
    await db.flush()
    return row


async def get_session(db: AsyncSession, key: str) -> SessionRow | None:
    return await db.get(SessionRow, key)


async def update_session_status(
    db: AsyncSession, key: str, status: str
) -> None:
    await db.execute(
        update(SessionRow)
        .where(SessionRow.key == key)
        .values(status=status, updated_at=datetime.now())
    )
    await db.flush()


async def update_session_config(
    db: AsyncSession,
    key: str,
    worker_url: str | None = None,
    model_config: dict[str, Any] | None = None,
    name: str | None = None,
) -> None:
    values: dict[str, Any] = {"updated_at": datetime.now()}
    if worker_url is not None:
        values["worker_url"] = worker_url
    if model_config is not None:
        values["model_config_json"] = json.dumps(model_config)
    if name is not None:
        values["name"] = name
    await db.execute(
        update(SessionRow).where(SessionRow.key == key).values(**values)
    )
    await db.flush()


async def update_soul(
    db: AsyncSession, session_key: str, soul_md: str | None
) -> None:
    """更新 session 的 soul.md 内容（角色/语气/人设）。"""
    await db.execute(
        update(SessionRow)
        .where(SessionRow.key == session_key)
        .values(soul_md=soul_md, updated_at=datetime.now())
    )
    await db.flush()


async def set_session_env(
    db: AsyncSession, session_key: str, name: str, value: str
) -> SessionEnvVarRow:
    res = await db.execute(
        select(SessionEnvVarRow).where(
            SessionEnvVarRow.session_key == session_key,
            SessionEnvVarRow.name == name,
        )
    )
    row = res.scalar_one_or_none()
    if row is None:
        row = SessionEnvVarRow(session_key=session_key, name=name, value=value)
        db.add(row)
    else:
        row.value = value
    await db.flush()
    return row


async def get_session_env_vars(
    db: AsyncSession, session_key: str
) -> dict[str, str]:
    res = await db.execute(
        select(SessionEnvVarRow).where(
            SessionEnvVarRow.session_key == session_key
        )
    )
    return {row.name: row.value for row in res.scalars()}


async def set_session_tools(
    db: AsyncSession, session_key: str, tool_names: list[str]
) -> None:
    # 简化：先删后建
    await db.execute(
        delete(SessionToolRow).where(SessionToolRow.session_key == session_key)
    )
    for name in tool_names:
        db.add(SessionToolRow(session_key=session_key, tool_name=name))
    await db.flush()


async def get_session_tools(db: AsyncSession, session_key: str) -> list[str]:
    res = await db.execute(
        select(SessionToolRow).where(SessionToolRow.session_key == session_key)
    )
    return [row.tool_name for row in res.scalars()]


# ──────────────── Pending / Messages ────────────────
async def enqueue_pending(
    db: AsyncSession,
    session_key: str,
    source: str,
    content: str,
    attachments: list[dict[str, Any]] | None = None,
) -> PendingMessageRow:
    row = PendingMessageRow(
        session_key=session_key,
        source=source,
        content=content,
        attachments_json=(
            json.dumps(attachments, ensure_ascii=False) if attachments else None
        ),
    )
    db.add(row)
    await db.flush()
    return row


async def drain_all_pending(
    db: AsyncSession, session_key: str
) -> list[PendingMessageRow]:
    """原子消费：UPDATE 标记 done 后返回所有刚消费的行。

    compact 类型优先（按 source='compact' 排前面），其它按 id 顺序。
    """
    res = await db.execute(
        select(PendingMessageRow)
        .where(
            PendingMessageRow.session_key == session_key,
            PendingMessageRow.status == "pending",  # noqa: E712
        )
        .order_by(
            # compact 优先（'compact' < 'notify' < 'send' 字典序也行，但显式更清晰）
            (PendingMessageRow.source != "compact"),
            PendingMessageRow.id,
        )
    )
    rows = list(res.scalars().all())
    if not rows:
        return []
    ids = [row.id for row in rows]
    await db.execute(
        update(PendingMessageRow)
        .where(PendingMessageRow.id.in_(ids))
        .values(status="done")
    )
    await db.flush()
    return rows


async def next_seq(db: AsyncSession, session_key: str) -> int:
    res = await db.execute(
        select(func.max(MessageRow.seq)).where(
            MessageRow.session_key == session_key
        )
    )
    cur = res.scalar_one()
    return (cur or 0) + 1


async def add_message(
    db: AsyncSession,
    session_key: str,
    role: str,
    content: str | None = None,
    tool_calls: list[dict[str, Any]] | None = None,
    tool_call_id: str | None = None,
    is_compaction: bool = False,
    cutoff_seq: int = 0,
    attachments: list[dict[str, Any]] | None = None,
) -> MessageRow:
    seq = await next_seq(db, session_key)
    row = MessageRow(
        session_key=session_key,
        seq=seq,
        role=role,
        content=content,
        tool_calls_json=json.dumps(tool_calls) if tool_calls else None,
        tool_call_id=tool_call_id,
        is_compaction=is_compaction,
        cutoff_seq=cutoff_seq,
        attachments_json=(
            json.dumps(attachments, ensure_ascii=False) if attachments else None
        ),
    )
    db.add(row)
    await db.flush()
    return row


async def load_history(
    db: AsyncSession, session_key: str, limit: int = 200
) -> list[MessageRow]:
    """基于 cutoff_seq 加载历史（compaction-aware）。"""
    res = await db.execute(
        select(MessageRow)
        .where(
            MessageRow.session_key == session_key,
            MessageRow.seq
            > (  # noqa: E712
                select(SessionRow.cutoff_seq)
                .where(SessionRow.key == session_key)
                .scalar_subquery()
            ),
        )
        .order_by(MessageRow.seq)
        .limit(limit)
    )
    return list(res.scalars().all())


async def set_cutoff_seq(db: AsyncSession, session_key: str, cutoff: int) -> None:
    await db.execute(
        update(SessionRow)
        .where(SessionRow.key == session_key)
        .values(cutoff_seq=cutoff, updated_at=datetime.now())
    )
    await db.flush()


# ──────────────── Tool Server / Registry ────────────────
async def register_tool_server(
    db: AsyncSession, name: str, url: str
) -> ToolServerRow:
    res = await db.execute(
        select(ToolServerRow).where(ToolServerRow.name == name)
    )
    row = res.scalar_one_or_none()
    if row is None:
        row = ToolServerRow(name=name, url=url)
        db.add(row)
    else:
        row.url = url
        row.is_deleted = False
    await db.flush()
    return row


async def list_tool_servers(db: AsyncSession) -> Sequence[ToolServerRow]:
    res = await db.execute(
        select(ToolServerRow).where(ToolServerRow.is_deleted == False)  # noqa: E712
    )
    return res.scalars().all()


async def upsert_tool_registry(
    db: AsyncSession,
    tool_name: str,
    server_url: str,
    description: str | None,
    parameters: dict[str, Any],
    tool_type: str = "tool",
    group_key: str | None = None,
    required_env: list[str] | None = None,
    optional_env: list[str] | None = None,
) -> ToolRegistryRow:
    res = await db.execute(
        select(ToolRegistryRow).where(ToolRegistryRow.tool_name == tool_name)
    )
    row = res.scalar_one_or_none()
    if row is None:
        row = ToolRegistryRow(
            tool_name=tool_name,
            server_url=server_url,
            description=description,
            parameters_json=json.dumps(parameters),
            tool_type=tool_type,
            group_key=group_key,
            required_env_json=json.dumps(required_env) if required_env else None,
            optional_env_json=json.dumps(optional_env) if optional_env else None,
        )
        db.add(row)
    else:
        row.server_url = server_url
        row.description = description
        row.parameters_json = json.dumps(parameters)
        row.tool_type = tool_type
        row.group_key = group_key
        row.required_env_json = (
            json.dumps(required_env) if required_env else None
        )
        row.optional_env_json = (
            json.dumps(optional_env) if optional_env else None
        )
    await db.flush()
    return row


async def get_tool_registry(
    db: AsyncSession, tool_name: str
) -> ToolRegistryRow | None:
    res = await db.execute(
        select(ToolRegistryRow).where(ToolRegistryRow.tool_name == tool_name)
    )
    return res.scalar_one_or_none()


async def list_tool_registry(db: AsyncSession) -> Sequence[ToolRegistryRow]:
    res = await db.execute(select(ToolRegistryRow))
    return res.scalars().all()


async def list_tool_registry_by_names(
    db: AsyncSession, names: list[str]
) -> list[ToolRegistryRow]:
    if not names:
        return []
    res = await db.execute(
        select(ToolRegistryRow).where(ToolRegistryRow.tool_name.in_(names))
    )
    return list(res.scalars().all())


# ──────────────── System Prompt ────────────────
async def list_system_prompts(
    db: AsyncSession, session_key: str
) -> Sequence[SystemPromptBlockRow]:
    res = await db.execute(
        select(SystemPromptBlockRow)
        .where(
            SystemPromptBlockRow.session_key == session_key,
            SystemPromptBlockRow.is_active == True,  # noqa: E712
        )
        .order_by(SystemPromptBlockRow.priority)
    )
    return res.scalars().all()


async def add_system_prompt(
    db: AsyncSession, session_key: str, content: str, priority: int = 0
) -> SystemPromptBlockRow:
    row = SystemPromptBlockRow(
        session_key=session_key, content=content, priority=priority
    )
    db.add(row)
    await db.flush()
    return row


# ──────────────── Tool Group Expansion ────────────────
async def list_expansions(
    db: AsyncSession, session_key: str
) -> Sequence[SessionToolExpansionRow]:
    res = await db.execute(
        select(SessionToolExpansionRow).where(
            SessionToolExpansionRow.session_key == session_key
        )
    )
    return res.scalars().all()


async def upsert_expansion(
    db: AsyncSession, session_key: str, group_key: str, expanded: bool, remaining: int
) -> SessionToolExpansionRow:
    res = await db.execute(
        select(SessionToolExpansionRow).where(
            SessionToolExpansionRow.session_key == session_key,
            SessionToolExpansionRow.group_key == group_key,
        )
    )
    row = res.scalar_one_or_none()
    if row is None:
        row = SessionToolExpansionRow(
            session_key=session_key,
            group_key=group_key,
            expanded=expanded,
            expand_rounds_remaining=remaining,
        )
        db.add(row)
    else:
        row.expanded = expanded
        row.expand_rounds_remaining = remaining
    await db.flush()
    return row


# ──────────────── Background Tasks ────────────────
async def insert_background_task(
    db: AsyncSession, session_key: str, task_id: str, tool_name: str
) -> BackgroundTaskRow:
    row = BackgroundTaskRow(
        session_key=session_key, task_id=task_id, tool_name=tool_name
    )
    db.add(row)
    await db.flush()
    return row


async def update_background_task(
    db: AsyncSession,
    task_id: str,
    status: str,
    result: dict[str, Any] | None = None,
) -> None:
    values: dict[str, Any] = {
        "status": status,
        "updated_at": datetime.now(),
    }
    if result is not None:
        values["result_json"] = json.dumps(result)
    await db.execute(
        update(BackgroundTaskRow)
        .where(BackgroundTaskRow.task_id == task_id)
        .values(**values)
    )
    await db.flush()


# ──────────────── Worker ────────────────
async def register_worker(
    db: AsyncSession, name: str, worker_url: str, wtype: str = "local"
) -> WorkerRow:
    res = await db.execute(select(WorkerRow).where(WorkerRow.name == name))
    row = res.scalar_one_or_none()
    if row is None:
        row = WorkerRow(name=name, worker_url=worker_url, type=wtype)
        db.add(row)
    else:
        row.worker_url = worker_url
        row.type = wtype
        row.is_deleted = False
    await db.flush()
    return row


async def list_workers(db: AsyncSession) -> Sequence[WorkerRow]:
    res = await db.execute(
        select(WorkerRow).where(WorkerRow.is_deleted == False)  # noqa: E712
    )
    return res.scalars().all()


# ──────────────── 超时恢复查询 ────────────────
async def find_stuck_sessions(
    db: AsyncSession, stuck_seconds: int = 120
) -> Sequence[SessionRow]:
    threshold = datetime.now() - timedelta(seconds=stuck_seconds)
    res = await db.execute(
        select(SessionRow).where(
            SessionRow.status == "waiting",
            SessionRow.updated_at < threshold,
            SessionRow.is_deleted == False,  # noqa: E712
        )
    )
    return res.scalars().all()


# ──────────────── Trace ────────────────
async def insert_trace(
    db: AsyncSession,
    session_key: str,
    run_id: str,
    round_index: int = 0,
    request: dict[str, Any] | None = None,
    response_events: list[dict[str, Any]] | None = None,
    tool_calls: list[dict[str, Any]] | None = None,
    tool_results: list[dict[str, Any]] | None = None,
    error: str | None = None,
    duration_ms: int = 0,
    usage: dict[str, int] | None = None,
    llm_config: dict[str, Any] | None = None,
) -> TraceRow:
    """插入一条 trace 记录。"""
    row = TraceRow(
        session_key=session_key,
        run_id=run_id,
        round_index=round_index,
        request_json=json.dumps(request, ensure_ascii=False) if request else None,
        response_events_json=(
            json.dumps(response_events, ensure_ascii=False) if response_events else None
        ),
        tool_calls_json=json.dumps(tool_calls) if tool_calls else None,
        tool_results_json=json.dumps(tool_results) if tool_results else None,
        error=error,
        duration_ms=duration_ms,
        usage_json=json.dumps(usage) if usage else None,
        llm_config_json=json.dumps(llm_config) if llm_config else None,
    )
    db.add(row)
    await db.flush()
    return row


async def list_traces_by_session(
    db: AsyncSession, session_key: str, limit: int = 100
) -> Sequence[TraceRow]:
    """列出 session 的所有 trace，按时间正序。"""
    res = await db.execute(
        select(TraceRow)
        .where(TraceRow.session_key == session_key)
        .order_by(TraceRow.id)
        .limit(limit)
    )
    return res.scalars().all()


async def count_traces_by_session(
    db: AsyncSession, session_key: str
) -> int:
    """统计 session 的 trace 数量。"""
    res = await db.execute(
        select(func.count()).select_from(TraceRow).where(
            TraceRow.session_key == session_key
        )
    )
    return res.scalar_one()


async def get_trace_by_run_id(
    db: AsyncSession, run_id: str
) -> TraceRow | None:
    """按 run_id 查找 trace。"""
    res = await db.execute(
        select(TraceRow).where(TraceRow.run_id == run_id)
    )
    return res.scalar_one_or_none()


async def delete_traces_before(
    db: AsyncSession, cutoff_time: datetime
) -> int:
    """删除 cutoff_time 之前的 trace，返回删除行数。"""
    res = await db.execute(
        delete(TraceRow).where(TraceRow.created_at < cutoff_time)
    )
    await db.flush()
    return res.rowcount or 0


# ──────────────── Dead Letter ────────────────
async def enqueue_dead_letter(
    db: AsyncSession,
    session_key: str,
    tool_name: str,
    call_id: str,
    error: str,
    arguments_json: str | None = None,
) -> PendingMessageRow:
    """工具重试耗尽后入队死信消息。

    写入 pending_messages 表，source="dead_letter"，
    下一轮 launch_llm_round 会 drain 到并作为 user 消息注入。
    """
    content = f"[dead_letter] tool={tool_name} call_id={call_id} error={error}"
    row = PendingMessageRow(
        session_key=session_key,
        source="dead_letter",
        content=content,
    )
    db.add(row)
    await db.flush()
    return row
