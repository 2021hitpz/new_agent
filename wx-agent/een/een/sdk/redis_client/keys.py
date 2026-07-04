"""Redis key 命名规范。"""
from __future__ import annotations


def session_lock_key(session_key: str) -> str:
    """分布式锁 (SETNX, TTL=300s)。"""
    return f"session:lock:{session_key}"


def pending_key(session_key: str, call_id: str) -> str:
    """工具 pending 追踪 (SET, TTL=120s)。"""
    return f"pending:{session_key}:{call_id}"


def round_key(session_key: str, run_id: str) -> str:
    """轮次计数器 (SET/DECR)。"""
    return f"round:{session_key}:{run_id}"


def batch_meta_key(session_key: str, run_id: str) -> str:
    """call_id→tool_name 映射 (HASH)。"""
    return f"batch_meta:{session_key}:{run_id}"


def pending_batch_key(session_key: str, run_id: str) -> str:
    """pending batch 追踪。"""
    return f"pending_batch:{session_key}:{run_id}"


def events_channel(session_key: str) -> str:
    """Pub/Sub 频道（流式事件广播）。"""
    return f"events:{session_key}"
