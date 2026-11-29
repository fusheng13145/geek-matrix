"""项目管理 API：CRUD、详情聚合（任务/日程/笔记/进度）、回收站接入。"""

import asyncio

from fastapi import APIRouter, HTTPException, Query

from app.api.deps import SessionDep, UserDep
from app.models.project import Project
from app.schemas.common import OkResp
from app.schemas.project import ProjectCreate, ProjectDetailOut, ProjectOut, ProjectUpdate
from app.services import project_service

router = APIRouter(prefix="/projects", tags=["projects"])


@router.get("/{project_id}/commits")
async def project_commits(db: SessionDep, ctx: UserDep, project_id: str, limit: int = 5):
    """最近 Git 提交（基于项目本地路径；无 .git/路径无效时返回空列表）。"""
    project = await project_service.get_project(db, project_id)
    if project is None:
        raise HTTPException(404, "项目不存在")
    local = (project.local_path or "").strip()
    if not local:
        return []

    async def _git_log():
        proc = await asyncio.create_subprocess_exec(
            "git", "-C", local, "log", "--pretty=format:%h|%an|%ad|%s",
            "--date=iso", "-n", str(max(1, min(limit, 20))),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=15)
        return proc.returncode, stdout.decode(errors="replace")

    try:
        code, out = await _git_log()
    except Exception:  # noqa: BLE001 git 不可用/路径无效/非仓库 → 空列表
        return []

    commits = []
    if code == 0:
        for line in out.splitlines():
            parts = line.split("|", 3)
            if len(parts) == 4:
                commits.append(
                    {"hash": parts[0], "author": parts[1], "date": parts[2], "message": parts[3]}
                )
    return commits


@router.get("", response_model=list[ProjectOut])
async def list_projects(
    db: SessionDep,
    ctx: UserDep,
    status: str | None = Query(default=None, description="active/completed/archived"),
    q: str | None = None,
):
    return await project_service.list_projects(db, ctx.user_id, status=status, q=q)


@router.post("", response_model=ProjectOut)
async def create_project(db: SessionDep, ctx: UserDep, data: ProjectCreate):
    project = await project_service.create_project(db, ctx.user_id, data)
    out = await project_service.list_projects(db, ctx.user_id)
    matched = next(p for p in out if p["id"] == project.id)
    return ProjectOut(**matched)


@router.get("/{project_id}", response_model=ProjectDetailOut)
async def project_detail(db: SessionDep, ctx: UserDep, project_id: str):
    project = await project_service.get_project(db, project_id)
    if project is None:
        raise HTTPException(404, "项目不存在")
    return await project_service.project_detail(db, ctx.user_id, project)


@router.patch("/{project_id}", response_model=ProjectOut)
async def update_project(db: SessionDep, ctx: UserDep, project_id: str, data: ProjectUpdate):
    project = await project_service.get_project(db, project_id)
    if project is None:
        raise HTTPException(404, "项目不存在")
    project = await project_service.update_project(db, project, data)
    out = await project_service.list_projects(db, ctx.user_id)
    matched = next(p for p in out if p["id"] == project.id)
    return ProjectOut(**matched)


@router.delete("/{project_id}", response_model=OkResp)
async def delete_project(db: SessionDep, ctx: UserDep, project_id: str):
    """软删除：进入回收站（关联待办/日程/笔记保留，project_id 置空由 SET NULL 处理）。"""
    project = await project_service.get_project(db, project_id)
    if project is None:
        raise HTTPException(404, "项目不存在")
    await project_service.soft_delete_project(db, project)
    return OkResp()
