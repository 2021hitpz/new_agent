"""launch_llm_round + _finish_or_drain — Agent Loop 的核心。

HTTP 回调驱动：
- launch_llm_round(): acquire lock → drain pending → load ctx → call LLM
                    → publish events → collect tool_calls → dispatch → _finish_or_drain
- _finish_or_drain(): 有 tool_calls → status="waiting"; 无 → status="idle"
                      + 检查 group_expansions/unavailable_tools → 重跑
                      + 检查 compaction → 入队 compact
- _post_tool_result_inline(): 工具失败/未注册时立即回 error result（不通过 /tool-result HTTP）
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from een.sdk.agents.expansion import expander
from een.sdk.db import crud
from een.sdk.db.engine import db_session
from een.sdk.harness import (
    LLMRequestContext,
    LLMStreamEvent,
    RoundEndContext,
    RoundStartContext,
    fire_hooks,
)
from een.sdk.llm.base import LLMRequest
from een.sdk.llm.factory import create_provider_from_config
from een.sdk.redis_client.client import get_redis

from ..config import config
from .compaction import maybe_compact
from .context_loader import (
    build_tool_defs_for_session,
    estimate_tokens,
    load_history,
    resolve_instructions,
    resolve_llm_config,
)
from .executor import dispatch_tool
from .pending import drain_all_pending, enqueue_pending

logger = logging.getLogger(__name__)


@dataclass
class RoundHandle:
    """单次 LLM 轮次的状态。"""

    session_key: str
    run_id: str
    assistant_text: str = ""
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    had_group_expansions: bool = False
    had_unavailable_tools: bool = False
    # 错误追踪
    error: str | None = None
    # LLM 工具名(sanitized) → 原始 tool_name 映射，dispatch 时反查
    tool_name_map: dict[str, str] = field(default_factory=dict)


# ──────────────── 公开入口 ────────────────
async def launch_llm_round(
    session_key: str, *, stop_if_no_pending: bool = True
) -> bool:
    """启动一轮 LLM 调用。

    Args:
        session_key: 会话 key
        stop_if_no_pending: 如果 True 且 drain 不到 pending 消息，直接返回（不调用 LLM）

    Returns:
        True 表示成功启动了一轮；False 表示因 busy 或无 pending 未启动。
    """
    rc = get_redis()
    # 0. 检查熔断器
    from een.sdk.harness.resilience import is_circuit_open

    if is_circuit_open(session_key):
        logger.warning("session %s 熔断器打开，跳过本轮", session_key)
        await rc.publish_event(
            session_key,
            {
                "type": "error",
                "error": "circuit breaker open: too many consecutive failures",
                "run_id": "",
            },
        )
        return False
    # 1. 获取分布式锁
    if not await rc.try_acquire_session(session_key, ttl_seconds=300):
        logger.debug("session %s busy，跳过本轮", session_key)
        return False
    try:
        # 2. 检查 session 状态：避免重入
        async with db_session() as db:
            s = await crud.get_session(db, session_key)
            if s is None:
                logger.warning("session 不存在: %s", session_key)
                return False
            if s.status == "running":
                logger.debug("session %s 已在 running，跳过", session_key)
                return False

        # 3. drain pending 消息
        pending = await drain_all_pending(session_key)
        if not pending:
            if stop_if_no_pending:
                logger.debug("session %s 无 pending，结束本轮", session_key)
                # 释放锁，状态保持 idle
                return False
            # 否则继续（如 group_expansion 后强制重跑）
        # 4. 把 pending 消息写入 messages 表（作为新的 user 输入）
        async with db_session() as db:
            for p in pending:
                if p.source == "compact":
                    # compact 不直接作为 user message；触发压缩逻辑
                    continue
                # 透传图片附件（pending → message）
                attachments = (
                    json.loads(p.attachments_json) if p.attachments_json else None
                )
                await crud.add_message(
                    db,
                    session_key=session_key,
                    role="user",
                    content=f"[{p.source}] {p.content}" if p.source != "send" else p.content,
                    attachments=attachments,
                )
        # 5. 处理 compact pending（在 LLM 调用前先压缩）
        has_compact = any(p.source == "compact" for p in pending)
        if has_compact:
            llm_cfg = await resolve_llm_config(session_key)
            await maybe_compact(
                session_key, llm_cfg, threshold=config.compaction_threshold
            )
        # 6. tick_expansions：每轮 LLM 调用前衰减 remaining
        await expander.tick(session_key)
        # 7. 设置状态为 running
        async with db_session() as db:
            await crud.update_session_status(db, session_key, "running")
        # 8. 真正跑 LLM round（在后台 task 中）
        asyncio.create_task(_run_llm_round_inner(session_key))
        return True
    except Exception as e:
        logger.exception("launch_llm_round 异常: %s", e)
        # 释放锁
        await rc.release_session(session_key)
        raise


async def _run_llm_round_inner(session_key: str) -> None:
    """实际的 LLM 调用 + 工具分发逻辑。"""
    rc = get_redis()
    run_id = uuid.uuid4().hex
    handle = RoundHandle(session_key=session_key, run_id=run_id)
    # Hook: round_start
    await fire_hooks(
        "round_start",
        RoundStartContext(
            session_key=session_key,
            run_id=run_id,
            started_at=int(time.time() * 1000),
        ),
    )
    try:
        # 加载上下文
        system_prompt = await resolve_instructions(session_key)
        tools, visible_names, _, name_map = await build_tool_defs_for_session(session_key)
        handle.tool_name_map = name_map
        history = await load_history(session_key)

        # 解析 LLM 配置
        llm_cfg = await resolve_llm_config(session_key)
        provider = create_provider_from_config(llm_cfg)

        req = LLMRequest(
            model=llm_cfg.get("model", "gpt-4o"),
            messages=history,
            tools=tools or None,
            system=system_prompt or None,
            temperature=llm_cfg.get("temperature", 0.7),
        )
        # Hook: llm_request（可改写 request）
        llm_ctx = await fire_hooks(
            "llm_request",
            LLMRequestContext(
                session_key=session_key,
                run_id=run_id,
                request=req,
                llm_config=llm_cfg,
            ),
        )
        req = llm_ctx.request
        # 通知前端开始
        started_at = int(time.time() * 1000)
        await rc.publish_event(
            session_key,
            {
                "type": "round_start",
                "run_id": run_id,
                "tools": visible_names,
                "started_at": started_at,
            },
        )
        # round_end hook 需要的累积值
        round_duration_ms = 0
        round_usage: dict[str, int] | None = None
        # 调用 LLM 流式
        async for ev in provider.stream(req):
            # Hook: llm_stream
            await fire_hooks(
                "llm_stream",
                LLMStreamEvent(
                    session_key=session_key,
                    run_id=run_id,
                    event=ev,
                ),
            )
            if ev.type == "text_delta" and ev.content:
                handle.assistant_text += ev.content
                await rc.publish_event(
                    session_key,
                    {"type": "text_delta", "content": ev.content, "run_id": run_id},
                )
            elif ev.type == "thinking_delta" and ev.content:
                await rc.publish_event(
                    session_key,
                    {"type": "thinking_delta", "content": ev.content, "run_id": run_id},
                )
            elif ev.type == "tool_call":
                handle.tool_calls.append(
                    {
                        "id": ev.tool_call_id,
                        "type": "function",
                        "function": {
                            "name": ev.tool_name or "",
                            "arguments": ev.tool_arguments or "{}",
                        },
                    }
                )
            elif ev.type == "error":
                handle.error = ev.error
                await rc.publish_event(
                    session_key,
                    {"type": "error", "error": ev.error, "run_id": run_id},
                )
                break
            elif ev.type == "done":
                duration_ms = int(time.time() * 1000) - started_at
                round_duration_ms = duration_ms
                round_usage = ev.usage
                if ev.usage:
                    await rc.publish_event(
                        session_key,
                        {
                            "type": "round_done",
                            "run_id": run_id,
                            "usage": ev.usage,
                            "duration_ms": duration_ms,
                        },
                    )
                else:
                    await rc.publish_event(
                        session_key,
                        {
                            "type": "round_done",
                            "run_id": run_id,
                            "duration_ms": duration_ms,
                        },
                    )
        # 保存 assistant 消息
        # 仅在确实有文本/工具调用时保存：避免 LLM 429 等错误（provider 已发 error 事件并 break）
        # 时，把完全空的 assistant 消息写入 DB，造成前端"无响应"假象
        if handle.assistant_text or handle.tool_calls:
            async with db_session() as db:
                await crud.add_message(
                    db,
                    session_key=session_key,
                    role="assistant",
                    content=handle.assistant_text or None,
                    tool_calls=handle.tool_calls or None,
                )
            # 通知前端 assistant 完成
            await rc.publish_event(
                session_key,
                {
                    "type": "assistant_message",
                    "content": handle.assistant_text,
                    "tool_calls": handle.tool_calls,
                    "run_id": run_id,
                },
            )
        # 处理 tool_calls（包含 group 展开）
        await _process_tool_calls(handle)
        # Hook: round_end
        await fire_hooks(
            "round_end",
            RoundEndContext(
                session_key=session_key,
                run_id=run_id,
                assistant_text=handle.assistant_text,
                tool_calls=handle.tool_calls,
                error=handle.error,
                duration_ms=round_duration_ms,
                usage=round_usage,
                llm_config=llm_cfg,
            ),
        )
        # 收尾
        await _finish_or_drain(handle)
    except Exception as e:
        logger.exception("_run_llm_round_inner 异常: %s", e)
        await rc.publish_event(
            session_key,
            {"type": "error", "error": str(e), "run_id": run_id},
        )
        async with db_session() as db:
            await crud.update_session_status(db, session_key, "idle")
    finally:
        await rc.release_session(session_key)


async def _process_tool_calls(handle: RoundHandle) -> None:
    """处理 LLM 返回的 tool_calls。"""
    if not handle.tool_calls:
        return
    rc = get_redis()
    # 查 worker_url
    async with db_session() as db:
        s = await crud.get_session(db, handle.session_key)
    worker_url = (s.worker_url if s else None) or ""

    # 检测 group 工具调用（展开/折叠）和子工具调用（刷新 remaining）
    actual_tool_calls: list[dict[str, Any]] = []
    call_id_to_tool: dict[str, str] = {}
    for tc in handle.tool_calls:
        fn = tc.get("function", {})
        name = fn.get("name", "")
        name = handle.tool_name_map.get(name, name)  # LLM 返回 sanitized name → 原始 tool_name
        args_str = fn.get("arguments", "{}")
        try:
            args = json.loads(args_str)
        except json.JSONDecodeError:
            args = {}
        # 检测是否为 group 工具
        async with db_session() as db:
            tool_entry = await crud.get_tool_registry(db, name)
        if tool_entry is not None and tool_entry.tool_type == "group":
            # group 工具：展开 / 折叠
            cmd = args.get("command", "expand")
            if cmd == "expand":
                await expander.expand(handle.session_key, name)
                handle.had_group_expansions = True
            else:
                await expander.collapse(handle.session_key, name)
            # 给 LLM 一个反馈消息
            async with db_session() as db:
                await crud.add_message(
                    db,
                    session_key=handle.session_key,
                    role="tool",
                    tool_call_id=tc.get("id"),
                    content=f"工具组 '{name}' 已{'展开' if cmd == 'expand' else '折叠'}，下一轮 LLM 将看到{'子工具' if cmd == 'expand' else 'group 占位符'}。",
                )
            continue
        # 子工具调用：刷新所在 group 的 remaining
        if "." in name:
            await expander.refresh_on_child_use(handle.session_key, name)
        actual_tool_calls.append(tc)

    if not actual_tool_calls:
        return

    # SET round counter = 实际工具调用数
    await rc.set_round_count(handle.session_key, handle.run_id, len(actual_tool_calls))
    await rc.set_pending_batch(handle.session_key, handle.run_id, ttl=180)

    # 并发 dispatch
    tasks = []
    for tc in actual_tool_calls:
        fn = tc.get("function", {})
        name = fn.get("name", "")
        name = handle.tool_name_map.get(name, name)  # 反查原始 tool_name（dispatch 用）
        args_str = fn.get("arguments", "{}")
        try:
            args = json.loads(args_str)
        except json.JSONDecodeError:
            args = {}
        tasks.append(
            dispatch_tool(
                handle.session_key, handle.run_id, name, args, worker_url,
                tool_call_id=tc.get("id", ""),
            )
        )
    call_ids = await asyncio.gather(*tasks, return_exceptions=False)
    for cid, tc in zip(call_ids, actual_tool_calls):
        call_id_to_tool[cid] = tc.get("function", {}).get("name", "")
    await rc.set_batch_meta(handle.session_key, handle.run_id, call_id_to_tool)


async def _finish_or_drain(handle: RoundHandle) -> None:
    """收尾：决定 session 状态 + 是否需要重跑。"""
    async with db_session() as db:
        s = await crud.get_session(db, handle.session_key)
    if s is None:
        return

    # 如果有 actual tool_calls（被 _process_tool_calls 处理），状态保持 running→waiting
    # 这里通过检查 Redis round counter 判断
    rc = get_redis()
    round_value = await rc.raw.get(
        f"round:{handle.session_key}:{handle.run_id}"
    )
    if round_value is not None:
        # 有未完成工具 → waiting
        async with db_session() as db:
            await crud.update_session_status(db, handle.session_key, "waiting")
        return

    # 无工具调用 → idle
    async with db_session() as db:
        await crud.update_session_status(db, handle.session_key, "idle")

    # 检查是否需要重跑（group 展开 / 工具不可用）
    if handle.had_group_expansions:
        logger.info("检测到 group 展开，重跑 session=%s", handle.session_key)
        await launch_llm_round(handle.session_key, stop_if_no_pending=False)
        return

    # 检查是否需要压缩
    messages = await load_history(handle.session_key)
    tokens = estimate_tokens(messages)
    if tokens > config.compaction_threshold:
        await enqueue_pending(
            handle.session_key,
            "compact",
            f"上下文超长({tokens} tokens)，需要压缩。",
        )
        await launch_llm_round(handle.session_key, stop_if_no_pending=False)
        return

    # 尝试 drain 更多 pending 消息
    await launch_llm_round(handle.session_key, stop_if_no_pending=True)


# ──────────────── 辅助 ────────────────
async def _post_tool_result_inline(
    session_key: str,
    call_id: str,
    run_id: str,
    content: str,
    is_error: bool = False,
) -> None:
    """工具未注册/分发失败时，直接调用本地 _handle_tool_result 逻辑。

    不走 HTTP，直接 INSERT message + DECR counter + 可能触发下一轮。
    """
    from .runner import _handle_tool_result
    await _handle_tool_result(
        session_key=session_key,
        call_id=call_id,
        run_id=run_id,
        content=content,
        is_error=is_error,
    )


async def _handle_tool_result(
    *,
    session_key: str,
    call_id: str,
    run_id: str,
    content: str,
    is_error: bool = False,
    attachments: list[dict] | None = None,
) -> None:
    """处理 tool-result：写消息 + DECR counter + 触发下一轮。"""
    rc = get_redis()
    # 1. 检查 pending key（防重复）
    if not await rc.check_pending(session_key, call_id):
        logger.warning("pending key 不存在，可能是重复回调 call_id=%s", call_id)
        return
    await rc.clear_pending(session_key, call_id)
    # 2. INSERT message (role=tool)
    # 取 call_id 对应的 tool_call_id（从 batch_meta hash）
    meta_key = f"batch_meta:{session_key}:{run_id}"
    _tool_name = await rc.raw.hget(meta_key, call_id)
    tool_call_id = call_id  # 简化：call_id 即作为 tool_call_id
    async with db_session() as db:
        await crud.add_message(
            db,
            session_key=session_key,
            role="tool",
            content=content,
            tool_call_id=tool_call_id,
            attachments=attachments,
        )
    # 3. DECR round counter
    remaining = await rc.decr_round(session_key, run_id)
    if remaining <= 0:
        # 所有工具完成 → 清理 Redis + 启动下一轮
        await rc.cleanup_round(session_key, run_id)
        await launch_llm_round(session_key, stop_if_no_pending=False)
