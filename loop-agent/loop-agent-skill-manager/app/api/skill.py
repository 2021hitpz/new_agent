"""Skill 工具端点：作为兼容层把 SKILL.md 暴露为 skill 工具。"""
from __future__ import annotations

from een.sdk.agents import ToolParams, ToolResult, session_key, tool
from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel

from ..config import config
from ..services.installer import install_skill_to_session
from ..services.loader import get_skill, list_skills, save_skill_zip

router = APIRouter()


# ──────────────── 管理 API ────────────────
@router.get("/skills")
async def list_all_skills() -> dict:
    """列出所有已加载的 skill。"""
    docs = list_skills(config.skills_dir)
    return {
        "skills": [
            {
                "name": d.name,
                "description": d.description,
                "path": str(d.file_path),
                "content_preview": d.content[:300],
            }
            for d in docs
        ]
    }


@router.get("/skills/{name}")
async def get_skill_content(name: str) -> dict:
    """获取指定 skill 的完整内容。"""
    doc = get_skill(config.skills_dir, name)
    if doc is None:
        raise HTTPException(status_code=404, detail=f"skill '{name}' 不存在")
    return {
        "name": doc.name,
        "description": doc.description,
        "content": doc.content,
    }


class InstallReq(BaseModel):
    session_key: str
    skill_name: str


@router.post("/skills/install")
async def install_skill(body: InstallReq) -> dict:
    """把 skill 安装到 session 的 Worker。"""
    doc = get_skill(config.skills_dir, body.skill_name)
    if doc is None:
        raise HTTPException(status_code=404, detail=f"skill '{body.skill_name}' 不存在")
    result = await install_skill_to_session(
        body.session_key, body.skill_name, doc.content
    )
    return result


@router.post("/skills/upload")
async def upload_skill(file: UploadFile = File(...)) -> dict:
    """上传 zip 压缩包，解压到 skills 目录。

    压缩包结构：
    - 含单一顶层目录 {name}/SKILL.md → name 取目录名
    - 无顶层目录（直接 SKILL.md）→ name 取上传文件名（去 .zip 后缀）
    """
    if not file.filename or not file.filename.lower().endswith(".zip"):
        raise HTTPException(status_code=400, detail="仅支持 .zip 文件")
    zip_bytes = await file.read()
    fallback_name = file.filename.rsplit(".", 1)[0]
    skill_dir, skill_name = save_skill_zip(config.skills_dir, zip_bytes, fallback_name)
    if skill_name is None or skill_dir is None:
        raise HTTPException(status_code=400, detail="无效的 zip 文件或空压缩包")
    doc = get_skill(config.skills_dir, skill_name)
    return {
        "ok": True,
        "name": doc.name if doc else skill_name,
        "description": doc.description if doc else "",
        "path": str(skill_dir / "SKILL.md"),
    }


# ──────────────── 作为 skill 工具暴露 ────────────────
class SkillToolParams(ToolParams):
    skill_name: str = ""
    instruction: str | None = None


@tool(
    name="skill",
    description=(
        "调用预定义的 skill（SKILL.md 工作流文档）。"
        "传 skill_name 获取该 skill 的完整 SOP 内容并遵循执行；"
        "传 skill_name='list' 或留空则返回所有可用 skill 的名称与简介列表。"
        "不确定有哪些 skill 时先传 'list' 查看。"
    ),
    timeout_seconds=15,
)
async def skill_tool(params: SkillToolParams) -> ToolResult:
    """作为 Tool 暴露给 LLM 的 skill 调用入口。"""
    # list 模式：返回所有 skill 的 name + description
    if not params.skill_name or params.skill_name.lower() == "list":
        docs = list_skills(config.skills_dir)
        if not docs:
            return ToolResult(content="[无可用 skill] skills_dir 为空或不存在")
        lines = ["## 可用 skill 列表"]
        for d in docs:
            desc = (d.description or "").strip().replace("\n", " ")
            if len(desc) > 80:
                desc = desc[:80] + "..."
            lines.append(f"- `{d.name}`: {desc}")
        lines.append("")
        lines.append(
            "调用 `skill` 工具并传上面的 skill_name 即可获取对应 SKILL.md 的完整 SOP。"
        )
        return ToolResult(content="\n".join(lines))

    doc = get_skill(config.skills_dir, params.skill_name)
    if doc is None:
        available = [d.name for d in list_skills(config.skills_dir)]
        return ToolResult(
            content=(
                f"[skill '{params.skill_name}' 不存在] "
                f"可用 skill: {available}"
            ),
            is_error=True,
        )
    # 同时安装到 Worker，便于 LLM 后续 read
    try:
        sk = session_key()
        await install_skill_to_session(sk, params.skill_name, doc.content)
    except Exception:
        pass  # 安装失败不阻塞
    prefix = (
        f"## Skill: {doc.name}\n\n"
        f"{doc.description}\n\n"
        f"--- SKILL.md 内容 ---\n"
    )
    suffix = "\n---\n请严格按照上述 SKILL.md 中的 SOP 执行任务。"
    return ToolResult(content=prefix + doc.content + suffix)
