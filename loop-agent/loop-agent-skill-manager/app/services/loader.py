"""SKILL.md 加载/解析。

SKILL.md 格式（frontmatter + 内容）：
    ---
    name: my-skill
    description: 这个 skill 做什么
    ---

    # 详细内容
    ...
"""
from __future__ import annotations

import io
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class SkillDoc:
    """加载后的 SKILL.md。"""

    name: str
    description: str
    content: str
    file_path: Path


_FRONTMATTER_RE = re.compile(
    r"^---\s*\n(.*?)\n---\s*\n(.*)$", re.DOTALL
)


def _parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    m = _FRONTMATTER_RE.match(text)
    if m is None:
        return {}, text
    meta_text, body = m.group(1), m.group(2)
    meta: dict[str, str] = {}
    for line in meta_text.splitlines():
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        meta[k.strip()] = v.strip()
    return meta, body


def load_skill_md(path: Path) -> SkillDoc | None:
    """加载单个 SKILL.md。"""
    if not path.exists() or not path.is_file():
        return None
    text = path.read_text(encoding="utf-8")
    meta, body = _parse_frontmatter(text)
    name = meta.get("name", path.parent.name)
    description = meta.get("description", "")
    return SkillDoc(
        name=name, description=description, content=body.strip(), file_path=path
    )


def list_skills(skills_dir: Path) -> list[SkillDoc]:
    """扫描 skills_dir 下所有 SKILL.md。"""
    if not skills_dir.exists() or not skills_dir.is_dir():
        return []
    out: list[SkillDoc] = []
    # 模式 1：skills_dir/SKILL.md
    top = skills_dir / "SKILL.md"
    if top.exists():
        doc = load_skill_md(top)
        if doc is not None:
            out.append(doc)
    # 模式 2：skills_dir/{name}/SKILL.md
    for child in sorted(skills_dir.iterdir()):
        if not child.is_dir():
            continue
        f = child / "SKILL.md"
        if f.exists():
            doc = load_skill_md(f)
            if doc is not None:
                out.append(doc)
    return out


def get_skill(skills_dir: Path, name: str) -> SkillDoc | None:
    """按 name 取单个 skill。"""
    for s in list_skills(skills_dir):
        if s.name == name:
            return s
    return None


def _safe_extract_member(target_root: Path, member: str, data: bytes) -> None:
    """安全解压单个 zip 成员到 target_root 下，防止 zip slip 路径穿越。"""
    member = member.replace("\\", "/")
    parts = [p for p in member.split("/") if p not in ("", ".", "..")]
    if not parts:
        return
    target = target_root.joinpath(*parts)
    # 二次校验：resolved 路径必须落在 target_root 之内
    try:
        target.resolve().relative_to(target_root.resolve())
    except ValueError:
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)


def save_skill_zip(
    skills_dir: Path, zip_bytes: bytes, fallback_name: str
) -> tuple[Path | None, str | None]:
    """从 zip 字节流解压 skill 到 skills_dir。

    支持两种压缩包结构：
    - 含单一顶层目录 {name}/SKILL.md → name 取目录名，解压到 skills_dir/{name}/
    - 无顶层目录（直接 SKILL.md）→ 用 fallback_name 创建目录后解压

    返回 (skill_dir, skill_name)；无效 zip 返回 (None, None)。
    """
    skills_dir.mkdir(parents=True, exist_ok=True)
    try:
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
    except zipfile.BadZipFile:
        return None, None
    with zf:
        file_entries = [n for n in zf.namelist() if not n.endswith("/")]
        if not file_entries:
            return None, None
        # 检测是否所有条目都在同一个顶层目录下
        top_dirs: set[str | None] = set()
        for n in file_entries:
            parts = n.split("/")
            top_dirs.add(parts[0] if len(parts) > 1 else None)
        if len(top_dirs) == 1 and None not in top_dirs:
            # 单一顶层目录：name 取目录名，直接解压到 skills_dir
            skill_name = next(iter(top_dirs))
            target_root = skills_dir
        else:
            # 无统一顶层目录：用 fallback_name 创建子目录
            skill_name = re.sub(r"[^\w\-]", "_", fallback_name)
            target_root = skills_dir / skill_name
            target_root.mkdir(parents=True, exist_ok=True)
        for n in file_entries:
            _safe_extract_member(target_root, n, zf.read(n))
    safe_name = re.sub(r"[^\w\-]", "_", skill_name)
    return skills_dir / safe_name, safe_name
