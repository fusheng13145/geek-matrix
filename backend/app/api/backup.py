"""数据备份 API：全库 JSON 导出 / 增量导入（用于本地存档与迁移）。"""

import json
from datetime import datetime as dt

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from app.api.deps import SessionDep, UserDep
from app.models.base import utcnow
from app.models.event import Event
from app.models.note import Note
from app.models.project import Project
from app.models.todo import Todo

router = APIRouter(prefix="/backup", tags=["backup"])


def _iso(value):
    return value.isoformat() if value else None


def _parse_ts(value):
    return dt.fromisoformat(value) if value else None


def _parse_tech(raw):
    try:
        return list(json.loads(raw or "[]"))
    except ValueError:
        return []


def _project_name(projects, project_id):
    if not project_id:
        return None
    for p in projects:
        if p.id == project_id:
            return p.name
    return None


@router.get("/export")
async def export_all(db: SessionDep, ctx: UserDep):
    """全库导出为 JSON（不含向量索引等派生数据，导入后可重建）。"""
    notes = list(
        (
            await db.execute(
                select(Note).where(Note.user_id == ctx.user_id, Note.deleted_at.is_(None))
            )
        ).scalars()
    )
    todos = list(
        (
            await db.execute(
                select(Todo).where(Todo.user_id == ctx.user_id, Todo.deleted_at.is_(None))
            )
        ).scalars()
    )
    events = list(
        (
            await db.execute(
                select(Event).where(Event.user_id == ctx.user_id, Event.deleted_at.is_(None))
            )
        ).scalars()
    )
    projects = list(
        (
            await db.execute(
                select(Project).where(Project.user_id == ctx.user_id, Project.deleted_at.is_(None))
            )
        ).scalars()
    )

    return {
        "version": 1,
        "exported_at": _iso(dt.now()),
        "projects": [
            {
                "name": p.name,
                "description": p.description,
                "status": p.status,
                "tech_stack": _parse_tech(p.tech_stack),
                "repo_url": p.repo_url,
                "local_path": p.local_path,
                "start_date": _iso(p.start_date),
            }
            for p in projects
        ],
        "notes": [
            {
                "title": n.title,
                "content": n.content,
                "status": n.status,
                "tags": [t.name for t in n.tags],
                "source_type": n.source_type,
                "source_url": n.source_url,
                "project": _project_name(projects, n.project_id),
                "created_at": _iso(n.created_at),
            }
            for n in notes
        ],
        "todos": [
            {
                "title": t.title,
                "description": t.description,
                "priority": t.priority,
                "status": t.status,
                "due_at": _iso(t.due_at),
                "project": _project_name(projects, t.project_id),
            }
            for t in todos
        ],
        "events": [
            {
                "title": e.title,
                "description": e.description,
                "start_at": _iso(e.start_at),
                "end_at": _iso(e.end_at),
                "all_day": e.all_day,
                "project": _project_name(projects, e.project_id),
            }
            for e in events
        ],
    }


class ImportReq(BaseModel):
    data: dict


@router.post("/import")
async def import_all(db: SessionDep, ctx: UserDep, payload: ImportReq):
    """增量导入：按名称匹配项目；不覆盖已有同名数据。返回导入计数。"""
    data = payload.data or {}
    if data.get("version") != 1:
        raise HTTPException(400, "不支持的备份版本")

    name_map: dict[str, str] = {}
    existing = list(
        (
            await db.execute(
                select(Project).where(Project.user_id == ctx.user_id, Project.deleted_at.is_(None))
            )
        ).scalars()
    )
    for p in existing:
        name_map[p.name] = p.id

    from app.schemas.project import ProjectCreate
    from app.services import project_service
    from app.services.note_service import ensure_tags

    counts = {"projects": 0, "notes": 0, "todos": 0, "events": 0}

    for pj in data.get("projects", []):
        if pj["name"] in name_map:
            continue
        created = await project_service.create_project(
            db,
            ctx.user_id,
            ProjectCreate(
                name=pj["name"],
                description=pj.get("description", ""),
                status=pj.get("status", "active"),
                tech_stack=pj.get("tech_stack", []),
                repo_url=pj.get("repo_url", ""),
                local_path=pj.get("local_path", ""),
            ),
        )
        name_map[created.name] = created.id
        counts["projects"] += 1

    for n in data.get("notes", []):
        dup = (
            await db.execute(
                select(Note).where(
                    Note.user_id == ctx.user_id,
                    Note.title == n["title"],
                    Note.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if dup is not None:
            continue
        note = Note(
            user_id=ctx.user_id,
            title=n["title"],
            content=n.get("content", ""),
            status=n.get("status", "published"),
            project_id=name_map.get(n.get("project") or "") or None,
            created_at=_parse_ts(n.get("created_at")) or utcnow(),
        )
        db.add(note)
        await db.flush()
        if n.get("tags"):
            from app.models.note import NoteTag

            tag_objs = await ensure_tags(db, n["tags"])
            for t in tag_objs:
                db.add(NoteTag(note_id=note.id, tag_id=t.id))
        counts["notes"] += 1

    for t in data.get("todos", []):
        todo = Todo(
            user_id=ctx.user_id,
            title=t["title"],
            description=t.get("description", ""),
            priority=t.get("priority", "medium"),
            status=t.get("status", "pending"),
            due_at=_parse_ts(t.get("due_at")),
            project_id=name_map.get(t.get("project") or "") or None,
        )
        db.add(todo)
        counts["todos"] += 1

    for e in data.get("events", []):
        event = Event(
            user_id=ctx.user_id,
            title=e["title"],
            description=e.get("description", ""),
            start_at=_parse_ts(e["start_at"]) or utcnow(),
            end_at=_parse_ts(e.get("end_at")),
            all_day=e.get("all_day", False),
            project_id=name_map.get(e.get("project") or "") or None,
        )
        db.add(event)
        counts["events"] += 1

    await db.commit()
    return {"imported": counts}
