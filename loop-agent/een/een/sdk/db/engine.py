"""SQLite 异步 engine + session factory。

使用 SQLAlchemy 2.0 async + aiosqlite。ORM 模型保持与 MySQL 兼容（避免 SQLite
特有语法），未来可无缝切换到 MySQL。
"""
from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from .models import Base

# 默认使用本地 SQLite 文件；通过环境变量可切换
_DEFAULT_URL = os.environ.get("DATABASE_URL", "sqlite+aiosqlite:///./loop_agent.db")

_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def engine() -> AsyncEngine:
    if _engine is None:
        raise RuntimeError("DB 未初始化，请先调用 init_db()")
    return _engine


def session_factory() -> async_sessionmaker[AsyncSession]:
    if _session_factory is None:
        raise RuntimeError("DB 未初始化，请先调用 init_db()")
    return _session_factory


async def init_db(url: str | None = None, echo: bool = False) -> None:
    """初始化 engine 并创建所有表。"""
    global _engine, _session_factory
    db_url = url or _DEFAULT_URL
    # SQLite 需要启用外键约束
    connect_args = {}
    if db_url.startswith("sqlite"):
        connect_args = {"check_same_thread": False}
    _engine = create_async_engine(db_url, echo=echo, connect_args=connect_args)
    _session_factory = async_sessionmaker(
        _engine, expire_on_commit=False, class_=AsyncSession
    )
    async with _engine.begin() as conn:
        # 逐表建表：多服务并发对同一 SQLite 文件执行 CREATE TABLE 时，
        # create_all 的 checkfirst 在竞态窗口内会误判表不存在，导致
        # "table already exists" 报错使服务启动失败。逐表 try/except
        # 容错已存在的表，根治本地模式 7 服务并发启动问题。
        await conn.run_sync(_create_tables_safe)
        # 轻量迁移：为旧库补 attachments_json 列。
        # create_all 只建不存在的表，不会给已存在的表加新列。
        await _migrate_add_attachments(conn)
        await _migrate_add_soul_md(conn)
        await _migrate_add_session_name(conn)
        await _migrate_add_traces_table(conn)
        await _migrate_aesthetic_preferences_scene(conn)


def _create_tables_safe(sync_conn) -> None:
    """逐表建表，忽略 'already exists' 错误（多服务并发场景）。"""
    for table in Base.metadata.sorted_tables:
        try:
            table.create(sync_conn, checkfirst=True)
        except Exception as e:
            if "already exists" in str(e).lower():
                continue
            raise


async def _migrate_add_attachments(conn) -> None:
    """为 messages / pending_messages 补 attachments_json 列（若缺失）。

    SQLite/MySQL 均兼容：列已存在时 ALTER TABLE 报错，忽略即可。
    """
    for table in ("messages", "pending_messages"):
        try:
            await conn.execute(
                text(f"ALTER TABLE {table} ADD COLUMN attachments_json TEXT")
            )
        except Exception:
            # 列已存在（或表不存在），忽略
            pass


async def _migrate_add_soul_md(conn) -> None:
    """为 sessions 补 soul_md 列（若缺失）。"""
    try:
        await conn.execute(
            text("ALTER TABLE sessions ADD COLUMN soul_md TEXT")
        )
    except Exception:
        pass


async def _migrate_add_session_name(conn) -> None:
    """为 sessions 补 name 列（若缺失）。"""
    try:
        await conn.execute(
            text("ALTER TABLE sessions ADD COLUMN name VARCHAR(128)")
        )
    except Exception:
        pass


async def _migrate_add_traces_table(conn) -> None:
    """创建 traces 表（如果不存在）。

    _create_tables_safe 已处理新库，此函数为旧库补建 traces 表 + 索引。
    """
    await conn.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS traces (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_key VARCHAR(128) NOT NULL,
                run_id VARCHAR(128) NOT NULL,
                round_index INTEGER DEFAULT 0 NOT NULL,
                request_json TEXT,
                response_events_json TEXT,
                tool_calls_json TEXT,
                tool_results_json TEXT,
                error TEXT,
                duration_ms INTEGER DEFAULT 0 NOT NULL,
                usage_json TEXT,
                llm_config_json TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
    )
    # 索引（IF NOT EXISTS 兼容 SQLite/MySQL）
    try:
        await conn.execute(
            text("CREATE INDEX IF NOT EXISTS ix_traces_session_key ON traces (session_key)")
        )
        await conn.execute(
            text("CREATE INDEX IF NOT EXISTS ix_traces_run_id ON traces (run_id)")
        )
    except Exception:
        pass


async def _migrate_aesthetic_preferences_scene(conn) -> None:
    """为 aesthetic_preferences 补 scene 列，并迁移唯一约束。

    旧唯一键 (account_id, dimension, value) → (account_id, scene, dimension, value)。
    存量行 scene='global'。SQLite 通过重建表完成；MySQL 走 ALTER。
    """
    # SQLite：用 PRAGMA 判断列是否存在
    try:
        rows = await conn.execute(text("PRAGMA table_info(aesthetic_preferences)"))
        cols = [r[1] for r in rows.fetchall()]
    except Exception:
        cols = None

    if cols is not None:
        if not cols or "scene" in cols:
            return
        await conn.execute(
            text(
                """
                CREATE TABLE aesthetic_preferences_new (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    account_id INTEGER NOT NULL,
                    scene VARCHAR(32) NOT NULL DEFAULT 'global',
                    dimension VARCHAR(64) NOT NULL,
                    value VARCHAR(128) NOT NULL,
                    score FLOAT NOT NULL DEFAULT 0.0,
                    confidence FLOAT NOT NULL DEFAULT 0.0,
                    evidence_weight FLOAT NOT NULL DEFAULT 0.0,
                    evidence_count INTEGER NOT NULL DEFAULT 0,
                    last_reason TEXT,
                    created_at DATETIME NOT NULL,
                    updated_at DATETIME NOT NULL,
                    UNIQUE (account_id, scene, dimension, value),
                    FOREIGN KEY(account_id) REFERENCES accounts (id) ON DELETE CASCADE
                )
                """
            )
        )
        await conn.execute(
            text(
                """
                INSERT INTO aesthetic_preferences_new (
                    id, account_id, scene, dimension, value, score, confidence,
                    evidence_weight, evidence_count, last_reason, created_at, updated_at
                )
                SELECT
                    id, account_id, 'global', dimension, value, score, confidence,
                    evidence_weight, evidence_count, last_reason, created_at, updated_at
                FROM aesthetic_preferences
                """
            )
        )
        await conn.execute(text("DROP TABLE aesthetic_preferences"))
        await conn.execute(
            text(
                "ALTER TABLE aesthetic_preferences_new "
                "RENAME TO aesthetic_preferences"
            )
        )
        try:
            await conn.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS "
                    "ix_aesthetic_preferences_account_id "
                    "ON aesthetic_preferences (account_id)"
                )
            )
        except Exception:
            pass
        return

    # MySQL / 其他：加列 + 换唯一索引
    try:
        await conn.execute(
            text(
                "ALTER TABLE aesthetic_preferences "
                "ADD COLUMN scene VARCHAR(32) NOT NULL DEFAULT 'global'"
            )
        )
    except Exception:
        return
    try:
        await conn.execute(
            text("ALTER TABLE aesthetic_preferences DROP INDEX uq_aesthetic_preference")
        )
    except Exception:
        pass
    try:
        await conn.execute(
            text(
                "ALTER TABLE aesthetic_preferences "
                "ADD UNIQUE KEY uq_aesthetic_preference_scene "
                "(account_id, scene, dimension, value)"
            )
        )
    except Exception:
        pass


@asynccontextmanager
async def db_session() -> AsyncIterator[AsyncSession]:
    """获取一个 DB session 的上下文管理器。"""
    async with session_factory()() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def get_db() -> AsyncIterator[AsyncSession]:
    """FastAPI 依赖注入用的 session 生成器。"""
    async with session_factory()() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
