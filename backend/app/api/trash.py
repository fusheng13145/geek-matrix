"""回收站 API：软删除的笔记/待办/日程，支持恢复与彻底删除。"""

from datetime import datetime

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from app.api.deps import SessionDep, UserDep
from app.models.base import utcnow
from app.models.event import Event
from app.models.note import Note
from app.models.project import Project
from app.models.todo import Todo
from app.services import embedding as embedding_service
from app.services import note_service

router = APIRouter(prefix="/trash", tags=["trash"])


@router.get("")
async def list_trash(db: SessionDep, ctx: UserDep):
    notes = list(
        (
            await db.execute(
                select(Note)
                .where(Note.user_id == ctx.user_id, Note.deleted_at.isnot(None))
                .order_by(Note.deleted_at.desc())
                .limit(200)
            )
        ).scalars()
    )
    todos = list(
        (
            await db.execute(
                select(Todo)
                .where(Todo.user_id == ctx.user_id, Todo.deleted_at.isnot(None))
                .order_by(Todo.deleted_at.desc())
                .limit(200)
            )
        ).scalars()
    )
    events = list(
        (
            await db.execute(
                select(Event)
                .where(Event.user_id == ctx.user_id, Event.deleted_at.isnot(None))
                .order_by(Event.deleted_at.desc())
                .limit(200)
            )
        ).scalars()
    )
    projects = list(
        (
            await db.execute(
                select(Project)
                .where(Project.user_id == ctx.user_id, Project.deleted_at.isnot(None))
                .order_by(Project.deleted_at.desc())
                .limit(200)
            )
        ).scalars()
    )
    return {
        "projects": [
            {"id": pj.id, "title": pj.name, "deleted_at": pj.deleted_at, "kind": "project"}
            for pj in projects
        ],
        "notes": [
            {"id": n.id, "title": n.title, "deleted_at": n.deleted_at, "kind": "note"}
            for n in notes
        ],
        "todos": [
            {"id": t.id, "title": t.title, "deleted_at": t.deleted_at, "kind": "todo"}
            for t in todos
        ],
        "events": [
            {"id": e.id, "title": e.title, "deleted_at": e.deleted_at, "kind": "event"}
            for e in events
        ],
    }


async def _get_trash_item(db, kind: str, item_id: str, user_id: str):  # noqa: ANN202
    if kind == "note":
        stmt = select(Note).where(Note.id == item_id, Note.deleted_at.isnot(None))
    elif kind == "todo":
        stmt = select(Todo).where(Todo.id == item_id, Todo.deleted_at.isnot(None))
    elif kind == "event":
        stmt = select(Event).where(Event.id == item_id, Event.deleted_at.isnot(None))
    elif kind == "project":
        stmt = select(Project).where(Project.id == item_id, Project.deleted_at.isnot(None))
    else:
        raise HTTPException(400, f"未知类型：{kind}")
    return (await db.execute(stmt)).scalar_one_or_none()


@router.post("/{kind}/{item_id}/restore")
async def restore_item(db: SessionDep, ctx: UserDep, kind: str, item_id: str):
    item = await _get_trash_item(db, kind, item_id, ctx.user_id)
    if item is None:
        raise HTTPException(404, "回收站中不存在该项")
    item.deleted_at = None
    if kind == "note":
        await note_service.restore_note(db, item)
    else:
        await db.commit()
    return {"ok": True, "id": item_id, "kind": kind}


@router.delete("/{kind}/{item_id}")
async def purge_item(db: SessionDep, ctx: UserDep, kind: str, item_id: str):
    """彻底删除（不可恢复）。"""
    item = await _get_trash_item(db, kind, item_id, ctx.user_id)
    if item is None:
        raise HTTPException(404, "回收站中不存在该项")
    if kind == "note":
        await embedding_service.index_note(db, item.id, "", "")  # 清空向量
        from app.models.smart import NoteChunk
        from sqlalchemy import delete as _delete

        await db.execute(_delete(NoteChunk).where(NoteChunk.note_id == item.id))
        await db.delete(item)
    else:
        await db.delete(item)
    await db.commit()
    return {"ok": True, "purged": item_id, "kind": kind}
