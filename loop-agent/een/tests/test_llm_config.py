"""Phase 1: resolve_llm_config 测试。

验证：
- 环境变量 fallback（无 yaml 文件时）
- ${ENV_VAR} 占位符解析
- session.model_config_json 覆盖全局配置
- session 配置与全局合并
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import pytest
import pytest_asyncio
import yaml

# 添加 session-manager 服务到 path
_SM_DIR = str(Path(__file__).parent.parent.parent / "loop-agent-session-manager")
if _SM_DIR not in sys.path:
    sys.path.insert(0, _SM_DIR)

from een.sdk.db import crud  # noqa: E402
from een.sdk.db.engine import db_session, init_db  # noqa: E402


@pytest_asyncio.fixture
async def setup_db_with_session():
    """临时 DB + account + session。"""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name
    db_url = f"sqlite+aiosqlite:///{db_path}"
    await init_db(db_url)
    async with db_session() as db:
        acc = await crud.create_account(db, "test-acc")
        await crud.create_session(db, "test-session", acc.id)
    yield db_url
    try:
        os.unlink(db_path)
    except OSError:
        pass


@pytest.mark.asyncio
async def test_env_var_fallback(setup_db_with_session, monkeypatch):
    """无 yaml 文件时，从环境变量读取配置。"""
    monkeypatch.setenv("LLM_CONFIG_FILE", "/nonexistent/path/llm_config.yaml")
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("LLM_API_KEY", "sk-test-key")
    monkeypatch.setenv("LLM_BASE_URL", "https://api.openai.com/v1")
    monkeypatch.setenv("LLM_MODEL", "gpt-4o-mini")

    from app.services.context_loader import resolve_llm_config

    cfg = await resolve_llm_config("test-session")
    assert cfg["provider"] == "openai"
    assert cfg["api_key"] == "sk-test-key"
    assert cfg["base_url"] == "https://api.openai.com/v1"
    assert cfg["model"] == "gpt-4o-mini"


@pytest.mark.asyncio
async def test_env_var_placeholder_resolution(setup_db_with_session, monkeypatch, tmp_path):
    """${ENV_VAR} 占位符在 yaml 配置中被解析。"""
    monkeypatch.setenv("MY_API_KEY", "sk-from-env")
    yaml_file = tmp_path / "llm_config.yaml"
    yaml_file.write_text(
        yaml.dump(
            {
                "default": "test",
                "providers": {
                    "test": {
                        "provider": "openai",
                        "api_key": "${MY_API_KEY}",
                        "base_url": "https://api.test.com/v1",
                        "model": "gpt-test",
                    }
                },
            }
        )
    )
    monkeypatch.setenv("LLM_CONFIG_FILE", str(yaml_file))

    from app.services.context_loader import resolve_llm_config

    cfg = await resolve_llm_config("test-session")
    assert cfg["api_key"] == "sk-from-env"
    assert cfg["model"] == "gpt-test"


@pytest.mark.asyncio
async def test_session_override_global(setup_db_with_session, monkeypatch, tmp_path):
    """session.model_config_json 覆盖全局配置。"""
    yaml_file = tmp_path / "llm_config.yaml"
    yaml_file.write_text(
        yaml.dump(
            {
                "default": "global",
                "providers": {
                    "global": {
                        "provider": "openai",
                        "api_key": "global-key",
                        "base_url": "https://api.global.com/v1",
                        "model": "gpt-global",
                    }
                },
            }
        )
    )
    monkeypatch.setenv("LLM_CONFIG_FILE", str(yaml_file))

    # 设置 session 级覆盖：换 model 和 temperature
    async with db_session() as db:
        await crud.update_session_config(
            db,
            "test-session",
            model_config={"model": "claude-3-opus", "temperature": 0.3},
        )

    from app.services.context_loader import resolve_llm_config

    cfg = await resolve_llm_config("test-session")
    # session 覆盖
    assert cfg["model"] == "claude-3-opus"
    assert cfg["temperature"] == 0.3
    # 全局保留
    assert cfg["api_key"] == "global-key"
    assert cfg["base_url"] == "https://api.global.com/v1"


@pytest.mark.asyncio
async def test_invalid_session_config_falls_back(setup_db_with_session, monkeypatch, tmp_path):
    """session.model_config_json JSON 解析失败时回退到全局配置。"""
    yaml_file = tmp_path / "llm_config.yaml"
    yaml_file.write_text(
        yaml.dump(
            {
                "default": "global",
                "providers": {
                    "global": {
                        "provider": "openai",
                        "api_key": "global-key",
                        "model": "gpt-global",
                    }
                },
            }
        )
    )
    monkeypatch.setenv("LLM_CONFIG_FILE", str(yaml_file))

    # 写入无效 JSON
    async with db_session() as db:
        await crud.update_session_config(db, "test-session", model_config=None)
        # 直接写无效 JSON 到 model_config_json
        from een.sdk.db.models import SessionRow
        from sqlalchemy import update
        await db.execute(
            update(SessionRow)
            .where(SessionRow.key == "test-session")
            .values(model_config_json="{invalid json")
        )
        await db.flush()

    from app.services.context_loader import resolve_llm_config

    cfg = await resolve_llm_config("test-session")
    # 应回退到全局
    assert cfg["model"] == "gpt-global"


@pytest.mark.asyncio
async def test_no_session_uses_global(setup_db_with_session, monkeypatch, tmp_path):
    """session 无 model_config_json 时使用全局配置。"""
    yaml_file = tmp_path / "llm_config.yaml"
    yaml_file.write_text(
        yaml.dump(
            {
                "default": "global",
                "providers": {
                    "global": {
                        "provider": "openai",
                        "api_key": "global-key",
                        "model": "gpt-global",
                    }
                },
            }
        )
    )
    monkeypatch.setenv("LLM_CONFIG_FILE", str(yaml_file))

    from app.services.context_loader import resolve_llm_config

    cfg = await resolve_llm_config("test-session")
    assert cfg["model"] == "gpt-global"
    assert cfg["provider"] == "openai"


@pytest.mark.asyncio
async def test_session_provider_name_reference(setup_db_with_session, monkeypatch, tmp_path):
    """session.model_config_json 存 {"provider_name": "haiku4.5"} 时引用 yaml provider。

    避免在 session 中存脱敏 api_key 后丢失真实 key —— provider_name 引用让后端从 yaml 取真实配置。
    """
    yaml_file = tmp_path / "llm_config.yaml"
    yaml_file.write_text(
        yaml.dump(
            {
                "default": "global",
                "providers": {
                    "global": {
                        "provider": "openai",
                        "api_key": "global-key",
                        "base_url": "https://api.global.com/v1",
                        "model": "gpt-global",
                    },
                    "haiku4.5": {
                        "provider": "anthropic",
                        "api_key": "haiku-real-key",
                        "base_url": "https://api.anthropic.com/v1",
                        "model": "claude-haiku-4.5",
                    },
                },
            }
        )
    )
    monkeypatch.setenv("LLM_CONFIG_FILE", str(yaml_file))

    async with db_session() as db:
        await crud.update_session_config(
            db,
            "test-session",
            model_config={"provider_name": "haiku4.5"},
        )

    from app.services.context_loader import resolve_llm_config

    cfg = await resolve_llm_config("test-session")
    # 引用 haiku4.5 的完整字段
    assert cfg["provider"] == "anthropic"
    assert cfg["api_key"] == "haiku-real-key"
    assert cfg["base_url"] == "https://api.anthropic.com/v1"
    assert cfg["model"] == "claude-haiku-4.5"
    # provider_name 不应残留在最终配置中
    assert "provider_name" not in cfg


@pytest.mark.asyncio
async def test_session_provider_name_with_override(
    setup_db_with_session, monkeypatch, tmp_path
):
    """provider_name 引用 + 额外字段浅合并覆盖 base。"""
    yaml_file = tmp_path / "llm_config.yaml"
    yaml_file.write_text(
        yaml.dump(
            {
                "default": "global",
                "providers": {
                    "global": {"provider": "openai", "api_key": "global-key"},
                    "haiku4.5": {
                        "provider": "anthropic",
                        "api_key": "haiku-real-key",
                        "model": "claude-haiku-4.5",
                    },
                },
            }
        )
    )
    monkeypatch.setenv("LLM_CONFIG_FILE", str(yaml_file))

    async with db_session() as db:
        await crud.update_session_config(
            db,
            "test-session",
            model_config={"provider_name": "haiku4.5", "temperature": 0.7},
        )

    from app.services.context_loader import resolve_llm_config

    cfg = await resolve_llm_config("test-session")
    assert cfg["provider"] == "anthropic"
    assert cfg["api_key"] == "haiku-real-key"
    assert cfg["model"] == "claude-haiku-4.5"
    # session 额外字段覆盖
    assert cfg["temperature"] == 0.7


@pytest.mark.asyncio
async def test_session_provider_name_not_found_falls_back(
    setup_db_with_session, monkeypatch, tmp_path
):
    """provider_name 指向不存在的 provider 时回退到 default。"""
    yaml_file = tmp_path / "llm_config.yaml"
    yaml_file.write_text(
        yaml.dump(
            {
                "default": "global",
                "providers": {
                    "global": {
                        "provider": "openai",
                        "api_key": "global-key",
                        "model": "gpt-global",
                    }
                },
            }
        )
    )
    monkeypatch.setenv("LLM_CONFIG_FILE", str(yaml_file))

    async with db_session() as db:
        await crud.update_session_config(
            db,
            "test-session",
            model_config={"provider_name": "nonexistent"},
        )

    from app.services.context_loader import resolve_llm_config

    cfg = await resolve_llm_config("test-session")
    # 回退到 default
    assert cfg["model"] == "gpt-global"
    assert cfg["api_key"] == "global-key"
