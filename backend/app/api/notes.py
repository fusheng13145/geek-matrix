"""知识库 API：笔记 CRUD + 标签 + 检索 + 发布 + Obsidian 导出 + 闪卡/导图/翻译。"""

import io
import zipfile
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.api.deps import SessionDep, UserDep
from app.models.note import Note, NoteTag, Tag
from app.models.smart import Flashcard
from app.plugins.ai.flashcards import FlashcardPlugin
from app.plugins.ai.translate import TranslatePlugin
from app.plugins.framework.tracking import track_plugin_call
from app.schemas.common import OkResp
from app.schemas.note import NoteCreate, NoteDetailOut, NoteSummary, NoteUpdate, SearchHit
from app.services import embedding as embedding_service
from app.services import note_service

router = APIRouter(prefix="/notes", tags=["notes"])


class TranslateReq(BaseModel):
    target_lang: str = Field(default="英文", max_length=30)


@router.get("", response_model=list[SearchHit] | list[NoteSummary])
async def list_notes(
    db: SessionDep, ctx: UserDep,
    q: str | None = None,
    status: str | None = None,
    tag: str | None = None,
    limit: int = 50,
    offset: int = 0,
):
    """q 有值时走全文检索（返回带片段），否则按条件列出笔记。"""
    if q:
        return await note_service.search_notes(db, q, limit=limit)
    notes = await note_service.list_notes(db, status=status, tag=tag, limit=limit, offset=offset, user_id=ctx.user_id)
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
async def create_note(db: SessionDep, ctx: UserDep, data: NoteCreate):
    note = await note_service.create_note(db, data, user_id=ctx.user_id)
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


# ---- 思维导图 / 闪卡 / 翻译 ----


@router.get("/{note_id}/mindmap")
async def note_mindmap(db: SessionDep, note_id: str):
    """从结构化知识点构建思维导图（antd Tree 数据 + markmap 兼容 Markdown）。"""
    note = await note_service.get_note(db, note_id)
    if note is None:
        raise HTTPException(404, "笔记不存在")
    kps = sorted(note.knowledge_points, key=lambda k: k.sort_order)

    def _label(kp):  # noqa: ANN001
        ts = f" [{kp.start_time}s]" if kp.start_time is not None else ""
        return f"{kp.title}{ts}"

    tree: list[dict] = []
    markdown_lines = [f"# {note.title}"]
    for kp in kps:
        if kp.level != 1:
            continue
        node = {"title": _label(kp), "key": kp.id, "children": []}
        markdown_lines.append(f"- {kp.title}")
        for child in kps:
            if child.level == 2 and child.sort_order > kp.sort_order and child.sort_order < kp.sort_order + 10:
                node["children"].append({"title": _label(child), "key": child.id, "children": []})
                markdown_lines.append(f"  - {child.title}")
        tree.append(node)

    return {"title": note.title, "tree": tree, "markdown": "\n".join(markdown_lines)}


@router.post("/{note_id}/flashcards")
async def generate_flashcards(db: SessionDep, note_id: str):
    """AI 生成闪卡（覆盖旧卡）。"""
    note = await note_service.get_note(db, note_id)
    if note is None:
        raise HTTPException(404, "笔记不存在")

    result = await track_plugin_call(
        "ai.flashcards",
        lambda: FlashcardPlugin().invoke({"title": note.title, "content": note.content}),
    )
    from sqlalchemy import delete

    await db.execute(delete(Flashcard).where(Flashcard.note_id == note_id))
    for i, card in enumerate(result.get("cards", [])):
        db.add(
            Flashcard(
                user_id=note.user_id,
                note_id=note_id,
                front=card.get("front", ""),
                back=card.get("back", ""),
                sort_order=i,
            )
        )
    await db.commit()

    cards = list(
        (
            await db.execute(
                select(Flashcard).where(Flashcard.note_id == note_id).order_by(Flashcard.sort_order)
            )
        ).scalars()
    )
    return [
        {"id": c.id, "front": c.front, "back": c.back, "sort_order": c.sort_order}
        for c in cards
    ]


@router.get("/{note_id}/flashcards")
async def list_flashcards(db: SessionDep, note_id: str):
    cards = list(
        (
            await db.execute(
                select(Flashcard).where(Flashcard.note_id == note_id).order_by(Flashcard.sort_order)
            )
        ).scalars()
    )
    return [
        {"id": c.id, "front": c.front, "back": c.back, "sort_order": c.sort_order}
        for c in cards
    ]


@router.post("/{note_id}/translate")
async def translate_note(db: SessionDep, note_id: str, data: TranslateReq):
    """AI 翻译笔记（保留 Markdown 结构，返回译文不落库）。"""
    note = await note_service.get_note(db, note_id)
    if note is None:
        raise HTTPException(404, "笔记不存在")
    result = await track_plugin_call(
        "ai.translate",
        lambda: TranslatePlugin().invoke({"text": note.content, "target_lang": data.target_lang}),
    )
    return {"translation": result["translation"], "target_lang": data.target_lang}

@router.get("/{note_id}/backlinks")
async def note_backlinks(db: SessionDep, ctx: UserDep, note_id: str):
    """反向链接：其他笔记中以 [[标题]] 形式引用本笔记的列表（Logseq/Obsidian 式）。"""
    note = await note_service.get_note(db, note_id)
    if note is None:
        raise HTTPException(404, "笔记不存在")
    if not note.title:
        return []
    needle = f"[[{note.title}]]"
    candidates = list(
        (
            await db.execute(
                select(Note).where(
                    Note.user_id == ctx.user_id,
                    Note.deleted_at.is_(None),
                    Note.id != note_id,
                    Note.content.like(f"%[[%"),
                )
            )
        ).scalars()
    )
    links = []
    for cand in candidates:
        if needle in cand.content:
            idx = cand.content.find(needle)
            excerpt = cand.content[max(0, idx - 40) : idx + len(needle) + 40].replace("\n", " ")
            links.append({"id": cand.id, "title": cand.title, "excerpt": excerpt})
    return links


@router.get("/{note_id}/related")
async def related_notes(db: SessionDep, ctx: UserDep, note_id: str, k: int = 3):
    """相关笔记推荐：基于笔记向量质心的语义近邻（Reor 式自动关联）。"""
    import numpy as np
    from app.models.smart import NoteChunk

    chunks = list(
        (
            await db.execute(
                select(NoteChunk)
                .where(NoteChunk.note_id == note_id, NoteChunk.embedding.isnot(None))
            )
        ).scalars()
    )
    if not chunks:
        return []
    dim = chunks[0].dim
    mats = [np.frombuffer(c.embedding, dtype=np.float32) for c in chunks if c.dim == dim]
    if not mats:
        return []
    centroid = np.mean(np.stack(mats), axis=0)

    rows = (
        await db.execute(
            select(NoteChunk, Note)
            .join(Note, Note.id == NoteChunk.note_id)
            .where(
                NoteChunk.embedding.isnot(None),
                Note.deleted_at.is_(None),
                NoteChunk.note_id != note_id,
            )
        )
    ).all()
    ids, mats2 = [], []
    for chunk, note in rows:
        if chunk.dim != dim:
            continue
        ids.append((chunk.note_id, note.title))
        mats2.append(np.frombuffer(chunk.embedding, dtype=np.float32))
    if not mats2:
        return []
    matrix = np.stack(mats2)
    norm = np.linalg.norm(matrix, axis=1) * (np.linalg.norm(centroid) or 1e-9)
    scores = (matrix @ centroid) / norm
    top_idx = np.argsort(scores)[::-1][:k]

    # 同一篇笔记的多个块去重，保留最高分
    best: dict[str, float] = {}
    for i in top_idx:
        nid, title = ids[i]
        best[nid] = max(best.get(nid, 0.0), float(scores[i]))
    return [
        {"id": nid, "title": title, "score": round(score, 4)}
        for nid, score in sorted(best.items(), key=lambda x: -x[1])[:k]
    ]
