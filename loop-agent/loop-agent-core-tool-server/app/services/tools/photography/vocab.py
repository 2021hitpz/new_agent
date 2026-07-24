"""偏好词汇归一化。"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

_VOCAB_PATH = Path(__file__).with_name("vocab.json")


@lru_cache(maxsize=1)
def _load_vocab() -> dict[str, Any]:
    if not _VOCAB_PATH.exists():
        return {"dimensions": {}}
    with open(_VOCAB_PATH, encoding="utf-8") as f:
        data = json.load(f)
    return data if isinstance(data, dict) else {"dimensions": {}}


def normalize_preference(dimension: str, value: str) -> tuple[str, str, bool]:
    """返回 (dimension, value, was_normalized)。"""
    dim = (dimension or "").strip().lower()[:64]
    val = (value or "").strip().lower()[:128]
    dims = _load_vocab().get("dimensions") or {}
    for prefix in (
        "portrait_",
        "street_",
        "landscape_",
        "travel_",
        "food_",
        "other_",
    ):
        if dim.startswith(prefix):
            dim = dim[len(prefix) :]
            break
    entry = dims.get(dim)
    if not entry:
        return dim, val, False
    aliases = entry.get("aliases") or {}
    canonical = set(entry.get("canonical") or [])
    if val in aliases:
        return dim, str(aliases[val]), True
    if val in canonical:
        return dim, val, True
    return dim, val, False


def normalize_signals(signals: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for signal in signals:
        dim, val, _ = normalize_preference(
            str(signal.get("dimension", "")),
            str(signal.get("value", "")),
        )
        item = dict(signal)
        item["dimension"] = dim
        item["value"] = val
        out.append(item)
    return out
