"""Phase 6: 韧性模块测试。

验证：
- 熔断器连续失败后打开
- 熔断器打开后 is_circuit_open 返回 True
- 成功后熔断器恢复
- 死信入队
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import pytest
import pytest_asyncio

# 添加 session-manager 服务到 path
_SM_DIR = str(Path(__file__).parent.parent.parent / "loop-agent-session-manager")
if _SM_DIR not in sys.path:
    sys.path.insert(0, _SM_DIR)

from een.sdk.db import crud  # noqa: E402
from een.sdk.db.engine import db_session, init_db  # noqa: E402
from een.sdk.harness import RoundEndContext, clear_hooks, fire_hooks  # noqa: E402
from een.sdk.harness.resilience import (  # noqa: E402
    CIRCUIT_FAILURE_THRESHOLD,
    install_resilience_hooks,
    is_circuit_open,
    reset_circuit,
)


@pytest.fixture(autouse=True)
def reset_circuits():
    """每个测试前重置熔断器状态。"""
    reset_circuit("resilience-test")
    yield
    reset_circuit("resilience-test")


@pytest.mark.asyncio
async def test_circuit_stays_closed_on_success():
    """成功轮次不触发熔断。"""
    clear_hooks()
    install_resilience_hooks()

    for i in range(3):
        await fire_hooks(
            "round_end",
            RoundEndContext(
                session_key="resilience-test",
                run_id=f"ok-{i}",
            ),
        )
    assert is_circuit_open("resilience-test") is False


@pytest.mark.asyncio
async def test_circuit_opens_after_threshold():
    """连续失败达到阈值后熔断器打开。"""
    clear_hooks()
    install_resilience_hooks()

    for i in range(CIRCUIT_FAILURE_THRESHOLD):
        await fire_hooks(
            "round_end",
            RoundEndContext(
                session_key="resilience-test",
                run_id=f"fail-{i}",
                error=f"error {i}",
            ),
        )
    assert is_circuit_open("resilience-test") is True


@pytest.mark.asyncio
async def test_circuit_below_threshold_stays_closed():
    """失败次数未达阈值时熔断器关闭。"""
    clear_hooks()
    install_resilience_hooks()

    for i in range(CIRCUIT_FAILURE_THRESHOLD - 1):
        await fire_hooks(
            "round_end",
            RoundEndContext(
                session_key="resilience-test",
                run_id=f"fail-{i}",
                error=f"error {i}",
            ),
        )
    assert is_circuit_open("resilience-test") is False


@pytest.mark.asyncio
async def test_circuit_recovers_on_success():
    """熔断后成功轮次恢复熔断器。"""
    clear_hooks()
    install_resilience_hooks()

    # 触发熔断
    for i in range(CIRCUIT_FAILURE_THRESHOLD):
        await fire_hooks(
            "round_end",
            RoundEndContext(
                session_key="resilience-test",
                run_id=f"fail-{i}",
                error=f"error {i}",
            ),
        )
    assert is_circuit_open("resilience-test") is True

    # 成功一轮
    await fire_hooks(
        "round_end",
        RoundEndContext(
            session_key="resilience-test",
            run_id="recovery",
        ),
    )
    assert is_circuit_open("resilience-test") is False


@pytest_asyncio.fixture
async def setup_db_for_dead_letter():
    """临时 DB + account + session。"""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name
    db_url = f"sqlite+aiosqlite:///{db_path}"
    await init_db(db_url)
    async with db_session() as db:
        acc = await crud.create_account(db, "dl-acc")
        await crud.create_session(db, "dl-session", acc.id)
    yield db_url
    try:
        os.unlink(db_path)
    except OSError:
        pass


@pytest.mark.asyncio
async def test_enqueue_dead_letter(setup_db_for_dead_letter):
    """死信消息正确写入 pending_messages。"""
    async with db_session() as db:
        await crud.enqueue_dead_letter(
            db,
            session_key="dl-session",
            tool_name="test.tool",
            call_id="c1",
            error="timeout after retries",
        )

    # 验证
    async with db_session() as db:
        pending = await crud.drain_all_pending(db, "dl-session")
    assert len(pending) == 1
    assert pending[0].source == "dead_letter"
    assert "test.tool" in pending[0].content
    assert "timeout after retries" in pending[0].content


@pytest.mark.asyncio
async def test_resilience_hooks_idempotent():
    """多次安装不重复注册。"""
    clear_hooks()
    from een.sdk.harness.registry import _hooks

    install_resilience_hooks()
    count1 = len(_hooks["round_end"])
    install_resilience_hooks()
    count2 = len(_hooks["round_end"])
    assert count1 == count2
