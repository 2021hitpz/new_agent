"""会话内稳定图片 ID 规范化。"""
from __future__ import annotations

import re
import uuid
from typing import Any

_IMG_RE = re.compile(r"^img_[0-9a-f]{8}$", re.IGNORECASE)


def normalize_stable_image_id(raw: str | None) -> str:
    """把 UUID / 任意 id 规范为 img_<8hex>。"""
    if raw:
        s = raw.strip()
        if _IMG_RE.match(s):
            return s.lower()
        hexpart = re.sub(r"[^0-9a-fA-F]", "", s)
        if len(hexpart) >= 8:
            return f"img_{hexpart[:8].lower()}"
    return f"img_{uuid.uuid4().hex[:8]}"


def normalize_attachments(
    attachments: list[dict[str, Any]] | None,
) -> list[dict[str, Any]] | None:
    if not attachments:
        return attachments
    used: set[str] = set()
    out: list[dict[str, Any]] = []
    for a in attachments:
        item = dict(a)
        sid = normalize_stable_image_id(item.get("id"))
        while sid in used:
            sid = f"img_{uuid.uuid4().hex[:8]}"
        used.add(sid)
        item["id"] = sid
        out.append(item)
    return out
