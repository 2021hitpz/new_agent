"""本地图像技术信号与感知哈希（Pillow）。"""
from __future__ import annotations

import base64
import io
import re
from typing import Any

from PIL import Image, ImageFilter, ImageOps, ImageStat

_DATA_URI_RE = re.compile(r"^data:([^;]+);base64,(.+)$", re.DOTALL)


def _pixel_values(img: Image.Image) -> list[int]:
    if hasattr(img, "get_flattened_data"):
        return list(img.get_flattened_data())  # type: ignore[attr-defined]
    return list(img.getdata())


def decode_data_uri(data: str) -> Image.Image:
    m = _DATA_URI_RE.match(data.strip())
    if m:
        raw = base64.b64decode(m.group(2))
    else:
        raw = base64.b64decode(data)
    img = Image.open(io.BytesIO(raw))
    img = ImageOps.exif_transpose(img)
    return img.convert("RGB")


def thumbnail(img: Image.Image, max_side: int = 1024) -> Image.Image:
    if max(img.size) <= max_side:
        return img
    copy = img.copy()
    copy.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
    return copy


def analyze_image(img: Image.Image) -> dict[str, Any]:
    """清晰度 / 曝光 / 噪点估计。"""
    small = thumbnail(img, 1024)
    gray = small.convert("L")
    # Laplacian-ish：边缘强度均值
    edges = gray.filter(ImageFilter.Kernel(
        size=(3, 3),
        kernel=[-1, -1, -1, -1, 8, -1, -1, -1, -1],
        scale=1,
        offset=128,
    ))
    edge_stat = ImageStat.Stat(edges)
    sharpness = float(edge_stat.var[0]) if edge_stat.var else 0.0

    hist = gray.histogram()
    total = sum(hist) or 1
    dark = sum(hist[:16]) / total
    bright = sum(hist[240:]) / total
    if bright > 0.18:
        exposure = "overexposed"
    elif dark > 0.25:
        exposure = "underexposed"
    else:
        exposure = "ok"

    # 简易噪点：原图与轻微模糊的差
    blurred = gray.filter(ImageFilter.GaussianBlur(radius=1))
    g_data = _pixel_values(gray)
    b_data = _pixel_values(blurred)
    noise_estimate = sum(abs(a - b) for a, b in zip(g_data, b_data)) / (
        len(g_data) or 1
    )

    flags: list[str] = []
    if sharpness < 80:
        flags.append("severe_blur")
    elif sharpness < 200:
        flags.append("soft_focus")
    if exposure == "overexposed":
        flags.append("overexposed")
    elif exposure == "underexposed":
        flags.append("underexposed")
    if noise_estimate > 12:
        flags.append("noisy")

    return {
        "sharpness": round(sharpness, 2),
        "exposure": exposure,
        "dark_ratio": round(dark, 4),
        "bright_ratio": round(bright, 4),
        "noise_estimate": round(noise_estimate, 2),
        "flags": flags,
        "width": img.width,
        "height": img.height,
    }


def average_hash(img: Image.Image, hash_size: int = 8) -> int:
    """aHash → 64-bit int。"""
    gray = thumbnail(img, 256).convert("L").resize(
        (hash_size, hash_size), Image.Resampling.LANCZOS
    )
    pixels = _pixel_values(gray)
    avg = sum(pixels) / len(pixels)
    bits = 0
    for i, p in enumerate(pixels):
        if p >= avg:
            bits |= 1 << i
    return bits


def hamming_distance(a: int, b: int) -> int:
    return (a ^ b).bit_count()


def cluster_hashes(
    items: list[tuple[str, int, float]],
    threshold: int = 8,
) -> list[dict[str, Any]]:
    """items: (stable_id, ahash, sharpness)。保守合簇。"""
    clusters: list[dict[str, Any]] = []
    assigned: set[str] = set()
    for i, (sid, h, sharp) in enumerate(items):
        if sid in assigned:
            continue
        members = [sid]
        best = sid
        best_sharp = sharp
        assigned.add(sid)
        for sid2, h2, sharp2 in items[i + 1 :]:
            if sid2 in assigned:
                continue
            if hamming_distance(h, h2) <= threshold:
                members.append(sid2)
                assigned.add(sid2)
                if sharp2 > best_sharp:
                    best = sid2
                    best_sharp = sharp2
        clusters.append(
            {
                "id": f"c{len(clusters) + 1}",
                "members": members,
                "best": best,
            }
        )
    return clusters
