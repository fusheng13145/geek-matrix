"""知识库 API：笔记 CRUD + 标签 + 全文检索 + 草稿发布。"""

from fastapi import APIRouter, HTTPException
from sqlalchemy import func, select

from app.api.deps import SessionDep
from app.models.note import Note, NoteTag, Tag
from app.schemas.common import OkResp
from app.schemas.note import NoteCreate, NoteDetailOut, NoteSummary, NoteUpdate, SearchHit
from app.services import note_service

router = APIRouter(prefix="/notes", tags=["notes"])


@router.get("", response_model=list[SearchHit] | list[NoteSummary])
async def list_notes(
    db: SessionDep,
    q: str | None = None,
    status: str | None = None,
    tag: str | None = None,
    limit: int = 50,
    offset: int = 0,
):
    """q 有值时走全文检索（返回带片段），否则按条件列出笔记。"""
    if q:
        return await note_service.search_notes(db, q, limit=limit)
    notes = await note_service.list_notes(db, status=status, tag=tag, limit=limit, offset=offset)
    return [NoteSummary.from_note(n) for n in notes]


@router.get("/tags", response_model=list[dict])
async def list_tags(db: SessionDep):
    """标签 + 笔记计数（供筛选器）。"""
    stmt = (
        select(Tag.name, func.count(NoteTag.note_id))
        .join(NoteTag, NoteTag.tag_id == Tag.id)
        .group_by(Tag.name)
        .order_by(func.count(NoteTag.note_id).desc())
    )
    rows = (await db.execute(stmt)).all()
    return [{"name": r[0], "count": r[1]} for r in rows]


@router.get("/{note_id}", response_model=NoteDetailOut)
async def get_note(db: SessionDep, note_id: str):
    note = await note_service.get_note(db, note_id)
    if note is None:
        raise HTTPException(404, "笔记不存在")
    return NoteDetailOut.from_note(note)


@router.post("", response_model=NoteDetailOut)
async def create_note(db: SessionDep, data: NoteCreate):
    note = await note_service.create_note(db, data)
    await db.refresh(note)
    return NoteDetailOut.from_note(note)


@router.patch("/{note_id}", response_model=NoteDetailOut)
async def update_note(db: SessionDep, note_id: str, data: NoteUpdate):
    note = await note_service.get_note(db, note_id)
    if note is None:
        raise HTTPException(404, "笔记不存在")
    note = await note_service.update_note(db, note, data)
    return NoteDetailOut.from_note(note)


@router.post("/{note_id}/publish", response_model=NoteDetailOut)
async def publish_note(db: SessionDep, note_id: str):
    note = await note_service.get_note(db, note_id)
    if note is None:
        raise HTTPException(404, "笔记不存在")
    note = await note_service.publish_note(db, note)
    return NoteDetailOut.from_note(note)


@router.delete("/{note_id}", response_model=OkResp)
async def delete_note(db: SessionDep, note_id: str):
    note = await note_service.get_note(db, note_id)
    if note is None:
        raise HTTPException(404, "笔记不存在")
    await note_service.delete_note(db, note)
    return OkResp()
