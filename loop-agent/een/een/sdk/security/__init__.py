"""安全模块：API Key 鉴权 + 审计日志。

- AuthMiddleware: 从 Authorization: Bearer 或 X-API-Key 提取 token，与 LOOP_AGENT_API_KEYS 环境变量比对
- audit hooks: round_start / tool_dispatch / round_end 三个 hook，用 structlog 输出 audit 级别日志
"""
from __future__ import annotations

from .audit import install_audit_hooks
from .middleware import AuthMiddleware

__all__ = ["AuthMiddleware", "install_audit_hooks"]
