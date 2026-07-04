"""LLM 配置管理 API —— 读写 llm_config.yaml + 测试 provider 连通性。"""
from __future__ import annotations

import os
import re
import logging
from pathlib import Path
from typing import Any

import yaml
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from een.sdk.llm.factory import create_provider_from_config
from een.sdk.llm.base import LLMRequest

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1")

_ENV_PATTERN = re.compile(r"\$\{(\w+)\}")


def _resolve_llm_config_path() -> Path:
    """解析 llm_config.yaml 的实际文件路径。"""
    env_path = os.environ.get("LLM_CONFIG_FILE")
    if env_path:
        return Path(env_path)
    for candidate in [
        Path(os.environ.get("CONFIG_DIR", "./config")) / "llm_config.yaml",
        Path("./config") / "llm_config.yaml",
        Path("llm_config.yaml"),
    ]:
        if candidate.exists():
            return candidate
    return Path("./config/llm_config.yaml")


def _resolve_env_vars(value: Any) -> Any:
    """递归解析 config 中的 ${ENV_VAR} 引用。"""
    if isinstance(value, str):
        return _ENV_PATTERN.sub(
            lambda m: os.environ.get(m.group(1), m.group(0)), value
        )
    if isinstance(value, dict):
        return {k: _resolve_env_vars(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_resolve_env_vars(v) for v in value]
    return value


def _mask_api_key(key: str) -> str:
    """脱敏 API key：保留前 4 位，其余用 **** 替换。${...} 引用不脱敏。"""
    if not key:
        return ""
    if key.startswith("${"):
        return key
    if len(key) <= 4:
        return "****"
    return key[:4] + "****"


def _mask_config(cfg: dict[str, Any]) -> dict[str, Any]:
    """脱敏 config 中所有 provider 的 api_key。"""
    result = dict(cfg)
    providers = result.get("providers", {})
    masked_providers = {}
    for name, prov in providers.items():
        prov_copy = dict(prov)
        if "api_key" in prov_copy:
            prov_copy["api_key"] = _mask_api_key(prov_copy["api_key"])
        masked_providers[name] = prov_copy
    result["providers"] = masked_providers
    return result


def _merge_api_keys(original: dict, incoming: dict) -> dict:
    """写入时恢复被脱敏的 api_key：如果 incoming 的 api_key 含 ****，用 original 的值。"""
    if not isinstance(incoming, dict):
        return incoming
    orig_providers = (original or {}).get("providers", {})
    inc_providers = incoming.get("providers", {})
    for name, prov in inc_providers.items():
        if isinstance(prov, dict) and "api_key" in prov:
            if "****" in str(prov["api_key"]):
                orig = orig_providers.get(name, {})
                if "api_key" in orig:
                    prov["api_key"] = orig["api_key"]
    return incoming


# ============================================================================
# Pydantic models
# ============================================================================

class LlmTestReq(BaseModel):
    """测试 provider 连通性。可传完整 config 或指定已有的 provider 名。"""
    config: dict[str, Any] | None = None
    provider_name: str | None = None
    message: str = "你好，请用一句话介绍你自己。"


# ============================================================================
# Endpoints
# ============================================================================

@router.get("/llm/config")
async def get_llm_config() -> dict[str, Any]:
    """读取 llm_config.yaml（api_key 脱敏）。"""
    path = _resolve_llm_config_path()
    if not path.exists():
        return {"default": "", "providers": {}}
    with path.open("r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}
    return _mask_config(cfg)


@router.put("/llm/config")
async def put_llm_config(body: dict[str, Any]) -> dict[str, Any]:
    """写入 llm_config.yaml。被脱敏的 api_key（含 ****）会自动恢复原值。"""
    path = _resolve_llm_config_path()
    # 读取现有配置以恢复脱敏的 api_key
    original = {}
    if path.exists():
        with path.open("r", encoding="utf-8") as f:
            original = yaml.safe_load(f) or {}
    merged = _merge_api_keys(original, body)
    # 确保目录存在
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        yaml.dump(merged, f, allow_unicode=True, default_flow_style=False, sort_keys=False)
    logger.info("LLM 配置已更新: %s", path)
    return {"ok": True}


@router.post("/llm/test")
async def test_llm(req: LlmTestReq) -> dict[str, Any]:
    """测试 provider 连通性，发送一条简单消息并返回响应。"""
    # 获取 provider config
    if req.provider_name:
        path = _resolve_llm_config_path()
        if not path.exists():
            raise HTTPException(404, f"配置文件不存在: {path}")
        with path.open("r", encoding="utf-8") as f:
            cfg = yaml.safe_load(f) or {}
        providers = cfg.get("providers", {})
        if req.provider_name not in providers:
            raise HTTPException(404, f"provider 不存在: {req.provider_name}")
        prov_cfg = providers[req.provider_name]
    elif req.config:
        prov_cfg = req.config
    else:
        raise HTTPException(400, "需要提供 config 或 provider_name")

    # 解析环境变量引用
    prov_cfg = _resolve_env_vars(prov_cfg)

    model = prov_cfg.get("model", "gpt-4o-mini")
    temperature = prov_cfg.get("temperature", 0.7)

    try:
        provider = create_provider_from_config(prov_cfg)
    except ValueError as e:
        return {"ok": False, "error": str(e)}

    llm_req = LLMRequest(
        model=model,
        messages=[{"role": "user", "content": req.message}],
        temperature=temperature,
    )

    try:
        result_text = ""
        error = None
        usage = None
        event_count = 0
        async for ev in provider.stream(llm_req):
            event_count += 1
            if ev.type == "text_delta":
                result_text += ev.content or ""
            elif ev.type == "error":
                error = ev.error
                break
            elif ev.type == "done":
                usage = ev.usage
                break
            # 安全限制：最多处理 100 个事件
            if event_count > 100:
                break

        if error:
            return {"ok": False, "error": error}
        return {
            "ok": True,
            "response": result_text[:1000],
            "events": event_count,
            "usage": usage,
        }
    except Exception as e:
        logger.exception("LLM 测试失败")
        return {"ok": False, "error": str(e)}
