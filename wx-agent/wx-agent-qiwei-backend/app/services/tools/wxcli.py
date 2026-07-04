"""wxcli.* 工具：查询学生数据/课程信息/4S 数据。"""
from __future__ import annotations

import logging

import httpx

from een.sdk.agents import tool, ToolParams, ToolResult, session_key, resolve_env
from een.sdk.agents.state import state
from ...config import config as qw_config  # noqa: TID252

logger = logging.getLogger(__name__)


async def _wxcli_get(path: str, params: dict | None = None) -> dict:
    sk = session_key()
    env_vars = await resolve_env(sk)
    token = env_vars.get("WXCLI_TOKEN", "")
    url = qw_config.wxcli_base_url.rstrip("/") + "/" + path.lstrip("/")
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    client = state.http_client or httpx.AsyncClient(timeout=30.0)
    resp = await client.get(url, params=params or {}, headers=headers, timeout=30.0)
    resp.raise_for_status()
    return resp.json()


class StudentQueryParams(ToolParams):
    student_id: str


@tool(
    name="wxcli.student",
    description="查询学生信息（学籍、班级、家长联系方式）。需要 WXCLI_TOKEN。",
    timeout_seconds=15,
    required_env=["WXCLI_TOKEN"],
)
async def wxcli_student(params: StudentQueryParams) -> ToolResult:
    try:
        data = await _wxcli_get(f"/api/students/{params.student_id}")
    except Exception as e:
        return ToolResult(
            content=f"[wxcli.student 失败] {e}", is_error=True
        )
    return ToolResult(
        content=(
            f"学生信息：\n"
            f"姓名: {data.get('name')}\n"
            f"学号: {data.get('student_id')}\n"
            f"班级: {data.get('class_name')}\n"
            f"家长: {data.get('parent_name')} ({data.get('parent_phone')})"
        )
    )


class CourseQueryParams(ToolParams):
    course_id: str


@tool(
    name="wxcli.course",
    description="查询课程信息（名称、教师、上课时间）。需要 WXCLI_TOKEN。",
    timeout_seconds=15,
    required_env=["WXCLI_TOKEN"],
)
async def wxcli_course(params: CourseQueryParams) -> ToolResult:
    try:
        data = await _wxcli_get(f"/api/courses/{params.course_id}")
    except Exception as e:
        return ToolResult(
            content=f"[wxcli.course 失败] {e}", is_error=True
        )
    return ToolResult(
        content=(
            f"课程信息：\n"
            f"名称: {data.get('name')}\n"
            f"教师: {data.get('teacher')}\n"
            f"时间: {data.get('schedule')}\n"
            f"教室: {data.get('classroom')}"
        )
    )


class FourSDataParams(ToolParams):
    data_type: str  # score / attendance / homework
    target_id: str


@tool(
    name="wxcli.4s-data",
    description="查询 4S 数据（成绩/考勤/作业）。data_type: score/attendance/homework。需要 WXCLI_TOKEN。",
    timeout_seconds=15,
    required_env=["WXCLI_TOKEN"],
)
async def wxcli_4s_data(params: FourSDataParams) -> ToolResult:
    try:
        data = await _wxcli_get(
            f"/api/4s/{params.data_type}",
            params={"target_id": params.target_id},
        )
    except Exception as e:
        return ToolResult(
            content=f"[wxcli.4s-data 失败] {e}", is_error=True
        )
    return ToolResult(
        content=f"4S 数据 ({params.data_type})：\n{data}"
    )
