"""Phase 7: 安全模块测试。

验证：
- AuthMiddleware 无 API Key 配置时跳过鉴权（开发模式）
- AuthMiddleware 有配置时：401（无 token）/ 401（错误 token）/ 200（正确 token）
- 公开路径跳过鉴权
- 审计 hook 正确注册并输出日志
"""
from __future__ import annotations

import logging
import os
from unittest.mock import patch

import pytest
from een.sdk.harness import (
    RoundEndContext,
    RoundStartContext,
    ToolDispatchContext,
    clear_hooks,
    fire_hooks,
)
from een.sdk.security import AuthMiddleware, install_audit_hooks
from fastapi import FastAPI
from fastapi.testclient import TestClient

# ──────────────── AuthMiddleware 测试 ────────────────


def _create_test_app() -> FastAPI:
    """创建带 AuthMiddleware 的最小 FastAPI app。"""
    app = FastAPI()

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    @app.get("/api/v1/secret")
    async def secret():
        return {"data": "top-secret"}

    app.add_middleware(AuthMiddleware)
    return app


def test_auth_skipped_when_no_api_keys():
    """LOOP_AGENT_API_KEYS 为空时跳过鉴权（开发模式）。"""
    with patch.dict(os.environ, {"LOOP_AGENT_API_KEYS": ""}, clear=False):
        app = _create_test_app()
        client = TestClient(app)

        # 无 token 也能访问
        resp = client.get("/api/v1/secret")
        assert resp.status_code == 200
        assert resp.json() == {"data": "top-secret"}


def test_auth_401_when_no_token():
    """有 API Key 配置但请求无 token → 401。"""
    with patch.dict(os.environ, {"LOOP_AGENT_API_KEYS": "key1,key2"}, clear=False):
        app = _create_test_app()
        client = TestClient(app)

        resp = client.get("/api/v1/secret")
        assert resp.status_code == 401
        assert "missing API key" in resp.json()["detail"]


def test_auth_401_when_wrong_token():
    """错误 token → 401。"""
    with patch.dict(os.environ, {"LOOP_AGENT_API_KEYS": "key1,key2"}, clear=False):
        app = _create_test_app()
        client = TestClient(app)

        resp = client.get(
            "/api/v1/secret",
            headers={"Authorization": "Bearer wrong-key"},
        )
        assert resp.status_code == 401
        assert "invalid API key" in resp.json()["detail"]


def test_auth_200_when_correct_token_bearer():
    """正确 Bearer token → 200。"""
    with patch.dict(os.environ, {"LOOP_AGENT_API_KEYS": "key1,key2"}, clear=False):
        app = _create_test_app()
        client = TestClient(app)

        resp = client.get(
            "/api/v1/secret",
            headers={"Authorization": "Bearer key1"},
        )
        assert resp.status_code == 200
        assert resp.json() == {"data": "top-secret"}


def test_auth_200_when_correct_token_x_api_key():
    """正确 X-API-Key header → 200。"""
    with patch.dict(os.environ, {"LOOP_AGENT_API_KEYS": "key1,key2"}, clear=False):
        app = _create_test_app()
        client = TestClient(app)

        resp = client.get(
            "/api/v1/secret",
            headers={"X-API-Key": "key2"},
        )
        assert resp.status_code == 200


def test_auth_public_path_skips_auth():
    """公开路径（/health）即使有 API Key 配置也跳过鉴权。"""
    with patch.dict(os.environ, {"LOOP_AGENT_API_KEYS": "key1,key2"}, clear=False):
        app = _create_test_app()
        client = TestClient(app)

        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json() == {"status": "ok"}


# ──────────────── 审计 hook 测试 ────────────────


@pytest.mark.asyncio
async def test_audit_hooks_fire(caplog):
    """审计 hook 在 fire_hooks 时被调用并输出日志。"""
    clear_hooks()
    install_audit_hooks()

    with caplog.at_level(logging.INFO, logger="audit"):
        await fire_hooks(
            "round_start",
            RoundStartContext(
                session_key="audit-test",
                run_id="run-1",
                started_at=1000,
            ),
        )
        await fire_hooks(
            "tool_dispatch",
            ToolDispatchContext(
                session_key="audit-test",
                run_id="run-1",
                tool_name="test.tool",
                call_id="call-1",
            ),
        )
        await fire_hooks(
            "round_end",
            RoundEndContext(
                session_key="audit-test",
                run_id="run-1",
                duration_ms=500,
            ),
        )

    audit_logs = [r for r in caplog.records if r.name == "audit"]
    assert len(audit_logs) >= 3
    assert any("round_start" in r.message for r in audit_logs)
    assert any("tool_dispatch" in r.message for r in audit_logs)
    assert any("round_end" in r.message for r in audit_logs)


@pytest.mark.asyncio
async def test_audit_hooks_idempotent():
    """多次安装不重复注册。"""
    clear_hooks()
    from een.sdk.harness.registry import _hooks

    install_audit_hooks()
    count_start = len(_hooks["round_start"])
    count_dispatch = len(_hooks["tool_dispatch"])
    count_end = len(_hooks["round_end"])

    install_audit_hooks()

    assert len(_hooks["round_start"]) == count_start
    assert len(_hooks["tool_dispatch"]) == count_dispatch
    assert len(_hooks["round_end"]) == count_end


@pytest.mark.asyncio
async def test_audit_round_end_with_error(caplog):
    """round_end 有 error 时审计日志记录 failed 状态。"""
    clear_hooks()
    install_audit_hooks()

    with caplog.at_level(logging.INFO, logger="audit"):
        await fire_hooks(
            "round_end",
            RoundEndContext(
                session_key="audit-test",
                run_id="run-err",
                error="timeout",
                duration_ms=3000,
            ),
        )

    audit_logs = [r for r in caplog.records if r.name == "audit"]
    assert any("round_end" in r.message and "failed" in r.message for r in audit_logs)
