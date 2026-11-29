"""知识库 API：笔记 CRUD + 标签 + 全文检索 + 草稿发布 + Obsidian 导出。"""

import io
import zipfile
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Response
from fastapi.responses import StreamingResponse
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


# ---- Obsidian 导出 ----


def _obsidian_markdown(note: Note) -> str:
    """Obsidian 兼容格式：YAML frontmatter + 正文。"""
    created = note.created_at.strftime("%Y-%m-%d %H:%M") if note.created_at else ""
    fm = [
        "---",
        f"title: {note.title}",
        f"created: {created}",
        f"status: {note.status}",
        f"source_type: {note.source_type or 'manual'}",
    ]
    if note.source_url:
        fm.append(f"source: {note.source_url}")
    if note.tags:
        fm.append("tags:")
        fm.extend(f"  - {t.name}" for t in note.tags)
    fm.append("---")
    return "\n".join(fm) + "\n\n" + (note.content or "")


def _safe_filename(name: str) -> str:
    import re as _re

    cleaned = _re.sub(r'[\\/:*?"<>|]', "_", name).strip()
    return (cleaned or "untitled")[:80]


@router.get("/{note_id}/export")
async def export_note(db: SessionDep, note_id: str):
    """导出单篇笔记为 Obsidian 兼容 Markdown。"""
    note = await note_service.get_note(db, note_id)
    if note is None:
        raise HTTPException(404, "笔记不存在")
    content = _obsidian_markdown(note)
    filename = quote(f"{_safe_filename(note.title)}.md")
    return Response(
        content=content.encode("utf-8"),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{filename}"},
    )


@router.get("/export/all")
async def export_all_notes(db: SessionDep):
    """全库导出：所有笔记打包为 zip（每篇一个 Obsidian Markdown 文件）。"""
    notes = (await db.execute(select(Note).order_by(Note.created_at))).scalars().all()
    if not notes:
        raise HTTPException(404, "知识库为空，没有可导出的笔记")

    buffer = io.BytesIO()
    used: set[str] = set()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for note in notes:
            name = _safe_filename(note.title)
            base, i = name, 2
            while f"{name}.md" in used:  # 重名去重
                name = f"{base} ({i})"
                i += 1
            used.add(f"{name}.md")
            zf.writestr(f"{name}.md", _obsidian_markdown(note))
    buffer.seek(0)
    return StreamingResponse(
        buffer,
        media_type="application/zip",
        headers={"Content-Disposition": "attachment; filename=geek-matrix-notes.zip"},
    )
