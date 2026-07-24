"""摄影工具辅助逻辑：词表归一、稳定 ID、图像分析。"""
from __future__ import annotations

import base64
import importlib.util
import io
import sys
from pathlib import Path

from PIL import Image

_ROOT = Path(__file__).resolve().parents[2]
_CTS_PHOTO = _ROOT / "loop-agent-core-tool-server/app/services/tools/photography"
_SM_IDS = _ROOT / "loop-agent-session-manager/app/services/image_ids.py"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


vocab = _load("photo_vocab", _CTS_PHOTO / "vocab.py")
image_ops = _load("photo_image_ops", _CTS_PHOTO / "image_ops.py")
image_ids = _load("sm_image_ids", _SM_IDS)


def test_normalize_preference_aliases():
    dim, val, ok = vocab.normalize_preference("portrait_lighting", "soft_natural_light")
    assert dim == "lighting"
    assert val == "soft_light"
    assert ok


def test_normalize_stable_image_id():
    assert image_ids.normalize_stable_image_id("img_abcd1234") == "img_abcd1234"
    assert image_ids.normalize_stable_image_id(
        "550e8400-e29b-41d4-a716-446655440000"
    ).startswith("img_")
    assert len(image_ids.normalize_stable_image_id(None)) == 12


def test_normalize_attachments_unique():
    atts = image_ids.normalize_attachments(
        [
            {"type": "image", "id": "img_aaaaaaaa", "data": "x"},
            {"type": "image", "id": "img_aaaaaaaa", "data": "y"},
        ]
    )
    assert atts is not None
    assert atts[0]["id"] != atts[1]["id"]


def _solid_png(color: tuple[int, int, int], size=(64, 64)) -> Image.Image:
    return Image.new("RGB", size, color)


def _pattern(kind: str) -> Image.Image:
    img = Image.new("RGB", (64, 64), (20, 20, 20))
    px = img.load()
    if kind == "left":
        for x in range(32):
            for y in range(64):
                px[x, y] = (220, 220, 220)
    elif kind == "left2":
        for x in range(30):
            for y in range(64):
                px[x, y] = (210, 210, 210)
    else:
        for x in range(64):
            for y in range(32):
                px[x, y] = (220, 40, 40)
    return img


def test_analyze_and_cluster():
    metrics = image_ops.analyze_image(_pattern("left"))
    assert "sharpness" in metrics
    assert "flags" in metrics

    a = image_ops.average_hash(_pattern("left"))
    b = image_ops.average_hash(_pattern("left2"))
    c = image_ops.average_hash(_pattern("top"))
    assert image_ops.hamming_distance(a, b) <= 8
    assert image_ops.hamming_distance(a, c) > 8
    clusters = image_ops.cluster_hashes(
        [
            ("img_aaa11111", a, 100.0),
            ("img_bbb22222", b, 120.0),
            ("img_ccc33333", c, 90.0),
        ],
        threshold=8,
    )
    assert len(clusters) >= 2
    left_cluster = next(cl for cl in clusters if "img_aaa11111" in cl["members"])
    assert "img_bbb22222" in left_cluster["members"]
    assert left_cluster["best"] == "img_bbb22222"


def test_png_roundtrip_for_analyze():
    buf = io.BytesIO()
    _solid_png((40, 80, 120)).save(buf, format="PNG")
    data = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
    img = image_ops.decode_data_uri(data)
    assert img.size == (64, 64)
