"""Redis 连接 + 分布式锁 + pub/sub + 原子 DECR。"""
from __future__ import annotations

import os
import uuid
from collections.abc import AsyncIterator
from typing import Any

import redis.asyncio as aioredis
from redis.exceptions import TimeoutError as RedisTimeoutError

from .keys import (
    batch_meta_key,
    events_channel,
    pending_batch_key,
    pending_key,
    round_key,
    session_lock_key,
)

# 锁 token 存到 thread-local / module-level 字典，便于释放时验证
_LOCK_TOKENS: dict[str, str] = {}

_DEFAULT_URL = os.environ.get(
    "REDIS_URL",
    "redis://:wx_agent_test@127.0.0.1:6379/0",
)


class RedisClient:
    """对 redis.asyncio 的轻封装，提供项目需要的语义。"""

    def __init__(self, url: str | None = None) -> None:
        self._url = url or _DEFAULT_URL
        self._redis: aioredis.Redis | None = None

    async def connect(self) -> None:
        if self._redis is None:
            self._redis = await aioredis.from_url(
                self._url, decode_responses=True
            )

    @property
    def raw(self) -> aioredis.Redis:
        if self._redis is None:
            raise RuntimeError("Redis 未初始化，请先调用 connect()")
        return self._redis

    async def close(self) -> None:
        if self._redis is not None:
            await self._redis.aclose()
            self._redis = None

    # ──────────────── 分布式锁 ────────────────
    async def try_acquire_session(
        self, session_key: str, ttl_seconds: int = 300
    ) -> bool:
        """SETNX 实现，TTL 默认 300s。"""
        token = str(uuid.uuid4())
        ok = await self.raw.set(
            session_lock_key(session_key), token, nx=True, ex=ttl_seconds
        )
        if ok:
            _LOCK_TOKENS[session_key] = token
            return True
        return False

    async def release_session(self, session_key: str) -> None:
        token = _LOCK_TOKENS.pop(session_key, None)
        if token is None:
            return
        # 用 Lua 保证只有持有 token 才能删
        script = (
            "if redis.call('get', KEYS[1]) == ARGV[1] "
            "then return redis.call('del', KEYS[1]) "
            "else return 0 end"
        )
        await self.raw.eval(script, 1, session_lock_key(session_key), token)

    # ──────────────── 工具 pending 追踪 ────────────────
    async def set_pending(
        self, session_key: str, call_id: str, ttl: int = 120
    ) -> None:
        await self.raw.set(pending_key(session_key, call_id), "1", ex=ttl)

    async def check_pending(self, session_key: str, call_id: str) -> bool:
        return bool(await self.raw.exists(pending_key(session_key, call_id)))

    async def clear_pending(self, session_key: str, call_id: str) -> None:
        await self.raw.delete(pending_key(session_key, call_id))

    # ──────────────── 轮次计数 ────────────────
    async def set_round_count(
        self, session_key: str, run_id: str, count: int
    ) -> None:
        await self.raw.set(round_key(session_key, run_id), str(count))

    async def decr_round(self, session_key: str, run_id: str) -> int:
        """原子减 1，返回剩余值。"""
        return await self.raw.decr(round_key(session_key, run_id))

    async def set_batch_meta(
        self,
        session_key: str,
        run_id: str,
        call_id_to_tool: dict[str, str],
    ) -> None:
        if not call_id_to_tool:
            return
        await self.raw.hset(
            batch_meta_key(session_key, run_id),
            mapping={k: v for k, v in call_id_to_tool.items()},
        )

    async def set_pending_batch(
        self, session_key: str, run_id: str, ttl: int = 180
    ) -> None:
        await self.raw.set(
            pending_batch_key(session_key, run_id), "1", ex=ttl
        )

    async def cleanup_round(
        self, session_key: str, run_id: str
    ) -> None:
        await self.raw.delete(
            round_key(session_key, run_id),
            batch_meta_key(session_key, run_id),
            pending_batch_key(session_key, run_id),
        )

    # ──────────────── 事件流（Redis Stream） ────────────────
    async def publish_event(
        self, session_key: str, event: dict[str, Any]
    ) -> str:
        """发布事件到 Redis Stream（XADD），返回 stream 消息 id。

        用 Stream 替代 Pub/Sub：事件持久化，断线重连可按 last_id 续读，
        不再丢失订阅前发布的事件。
        """
        import json

        stream = events_channel(session_key)
        msg_id = await self.raw.xadd(
            stream,
            {"data": json.dumps(event, ensure_ascii=False)},
            maxlen=1000,
            approximate=True,  # 保留最近 1000 条，防 Stream 无限膨胀
        )
        return msg_id

    async def read_events(
        self,
        session_key: str,
        last_id: str = "$",
        block_ms: int = 15000,
    ) -> AsyncIterator[tuple[str | None, dict[str, Any] | None]]:
        """从 Redis Stream 续读事件（XREAD BLOCK）。

        - last_id="$"：只读新事件（首次连接）
        - last_id=<msg_id>：从该 id 之后续读（断线重连补回错过事件）
        - 超时（无新事件）yield (None, None)，调用方可发 keepalive
        - redis-py async 默认 socket_timeout=5s，会先于 block_ms 触发
          RedisTimeoutError；此处捕获当作 keepalive 时机（连接仍可用，重试即可）。
          其它异常（如 ConnectionError，Redis 不可达）向上传播以结束流、触发客户端重连。
        """
        import json

        stream = events_channel(session_key)
        while True:
            try:
                resp = await self.raw.xread(
                    {stream: last_id}, block=block_ms, count=100
                )
            except RedisTimeoutError:
                # socket 读超时（block 未到期）→ keepalive 时机
                yield None, None
                continue
            if not resp:
                yield None, None  # block 超时无数据 → keepalive
                continue
            for _stream, msgs in resp:
                for msg_id, fields in msgs:
                    last_id = msg_id
                    data = fields.get("data")
                    if isinstance(data, bytes):
                        data = data.decode("utf-8")
                    try:
                        yield msg_id, json.loads(data)
                    except json.JSONDecodeError:
                        continue

    async def subscribe(
        self, session_key: str
    ) -> AsyncIterator[dict[str, Any]]:
        """[已废弃] 订阅 session 事件流（Pub/Sub）。

        保留向后兼容；events.py 已改用 read_events（Redis Stream）。
        """
        import json

        pubsub = self.raw.pubsub()
        await pubsub.subscribe(events_channel(session_key))
        try:
            async for message in pubsub.listen():
                if message["type"] != "message":
                    continue
                data = message["data"]
                if isinstance(data, bytes):
                    data = data.decode("utf-8")
                try:
                    yield json.loads(data)
                except json.JSONDecodeError:
                    continue
        finally:
            await pubsub.unsubscribe(events_channel(session_key))
            await pubsub.aclose()


# ──────────────── 全局实例 ────────────────
_global_client: RedisClient | None = None


async def init_redis(url: str | None = None) -> RedisClient:
    global _global_client
    _global_client = RedisClient(url)
    await _global_client.connect()
    return _global_client


def get_redis() -> RedisClient:
    if _global_client is None:
        raise RuntimeError("Redis 未初始化，请先调用 init_redis()")
    return _global_client
