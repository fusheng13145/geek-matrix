"""项目服务：CRUD、详情聚合（任务/日程/笔记）、进度统计。"""

import json

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import DEFAULT_USER_ID
from app.models.base import utcnow
from app.models.event import Event
from app.models.note import Note
from app.models.project import Project
from app.models.todo import Todo
from app.schemas.project import ProjectCreate, ProjectUpdate


def _parse_tech(raw: str) -> list[str]:
    try:
        return list(json.loads(raw or "[]"))
    except ValueError:
        return []


def _to_out(project: Project, todos_total: int = 0, todos_done: int = 0) -> dict:
    return {
        "id": project.id,
        "name": project.name,
        "description": project.description,
        "status": project.status,
        "tech_stack": _parse_tech(project.tech_stack),
        "repo_url": project.repo_url,
        "local_path": project.local_path,
        "start_date": project.start_date,
        "todos_total": todos_total,
        "todos_done": todos_done,
        "created_at": project.created_at,
        "updated_at": project.updated_at,
    }


async def get_project(session: AsyncSession, project_id: str, include_deleted: bool = False) -> Project | None:
    stmt = select(Project).where(Project.id == project_id)
    if not include_deleted:
        stmt = stmt.where(Project.deleted_at.is_(None))
    return (await session.execute(stmt)).scalar_one_or_none()


async def list_projects(
    session: AsyncSession, user_id: str, status: str | None = None, q: str | None = None
) -> list[dict]:
    stmt = select(Project).where(
        Project.user_id == user_id, Project.deleted_at.is_(None)
    )
    if status:
        stmt = stmt.where(Project.status == status)
    if q:
        stmt = stmt.where(Project.name.ilike(f"%{q}%"))
    stmt = stmt.order_by(Project.updated_at.desc())
    projects = list((await session.execute(stmt)).scalars())

    # 任务进度聚合
    counts = {}
    if projects:
        pid_list = [p.id for p in projects]
        rows = (
            await session.execute(
                select(Todo.project_id, func.count(Todo.id), func.sum(Todo.status == "done"))
                .where(Todo.user_id == user_id, Todo.deleted_at.is_(None), Todo.project_id.in_(pid_list))
                .group_by(Todo.project_id)
            )
        ).all()
        counts = {pid: (total or 0, done or 0) for pid, total, done in rows}

    return [
        _to_out(p, *(counts.get(p.id, (0, 0))))
        for p in projects
    ]


async def create_project(session: AsyncSession, user_id: str, data: ProjectCreate) -> Project:
    # 同名项目友好拒绝
    dup = (
        await session.execute(
            select(Project).where(
                Project.user_id == user_id,
                Project.name == data.name,
                Project.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if dup is not None:
        from fastapi import HTTPException

        raise HTTPException(409, "已存在同名项目")

    project = Project(
        user_id=user_id,
        name=data.name,
        description=data.description,
        status=data.status,
        tech_stack=json.dumps(data.tech_stack, ensure_ascii=False),
        repo_url=data.repo_url,
        local_path=data.local_path,
        start_date=data.start_date,
    )
    session.add(project)
    await session.commit()
    await session.refresh(project)
    return project


async def update_project(session: AsyncSession, project: Project, data: ProjectUpdate) -> Project:
    payload = data.model_dump(exclude_unset=True)
    for key, value in payload.items():
        if key == "tech_stack" and value is not None:
            project.tech_stack = json.dumps(value, ensure_ascii=False)
        else:
            setattr(project, key, value)
    await session.commit()
    await session.refresh(project)
    return project


async def soft_delete_project(session: AsyncSession, project: Project) -> None:
    project.deleted_at = utcnow()
    await session.commit()


async def project_detail(session: AsyncSession, user_id: str, project: Project) -> dict:
    todos = list(
        (
            await session.execute(
                select(Todo)
                .where(
                    Todo.user_id == user_id, Todo.project_id == project.id,
                    Todo.deleted_at.is_(None),
                )
                .order_by(Todo.status, Todo.due_at.isnot(None), Todo.due_at)
            )
        ).scalars()
    )
    events = list(
        (
            await session.execute(
                select(Event)
                .where(
                    Event.user_id == user_id, Event.project_id == project.id,
                    Event.deleted_at.is_(None),
                )
                .order_by(Event.start_at.desc())
                .limit(50)
            )
        ).scalars()
    )
    notes = list(
        (
            await session.execute(
                select(Note)
                .where(
                    Note.user_id == user_id, Note.project_id == project.id,
                    Note.deleted_at.is_(None),
                )
                .order_by(Note.updated_at.desc())
                .limit(50)
            )
        ).scalars()
    )

    done = sum(1 for t in todos if t.status == "done")
    out = _to_out(project, len(todos), done)
    out.update(
        {
            "todos": [
                {"id": t.id, "title": t.title, "status": t.status,
                 "priority": t.priority, "due_at": t.due_at}
                for t in todos
            ],
            "events": [
                {"id": e.id, "title": e.title, "start_at": e.start_at, "all_day": e.all_day}
                for e in events
            ],
            "notes": [
                {"id": n.id, "title": n.title, "status": n.status, "updated_at": n.updated_at}
                for n in notes
            ],
            "events_count": len(events),
            "notes_count": len(notes),
        }
    )
    return out
