"""项目管理 API：CRUD、详情聚合（任务/日程/笔记/进度）、回收站接入。"""

from fastapi import APIRouter, HTTPException, Query

from app.api.deps import SessionDep, UserDep
from app.models.project import Project
from app.schemas.common import OkResp
from app.schemas.project import ProjectCreate, ProjectDetailOut, ProjectOut, ProjectUpdate
from app.services import project_service

router = APIRouter(prefix="/projects", tags=["projects"])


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
