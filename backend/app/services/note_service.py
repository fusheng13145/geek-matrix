"""笔记服务：CRUD、标签管理（含自动对齐）、全文检索、向量索引、草稿发布、复习联动。"""

import logging
import re

from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import DEFAULT_USER_ID
from app.models.base import utcnow
from app.models.note import Note, NoteTag, Tag
from app.schemas.note import NoteCreate, NoteUpdate, SearchHit, NoteSummary
from app.services import embedding as embedding_service
from app.services import fts, review as review_service

logger = logging.getLogger(__name__)


def _norm_tag(name: str) -> str:
    """标签规范化：去空白/#/连接符，小写。"""
    return re.sub(r"[\s#\-_·、]+", "", name).lower()


async def ensure_tags(session: AsyncSession, names: list[str], user_id: str = DEFAULT_USER_ID) -> list[Tag]:
    """按名称获取或创建标签；自动对齐现有标签体系。

    对齐规则：规范化后完全一致直接复用；否则做双向包含匹配
    （如「python 编程」↔ 已有「python」），避免同义标签碎片化。
    """
    existing_rows = (
        await session.execute(select(Tag).where(Tag.user_id == user_id))
    ).scalars().all()
    norm_map: dict[str, Tag] = {_norm_tag(t.name): t for t in existing_rows if _norm_tag(t.name)}

    tags: list[Tag] = []
    seen: set[str] = set()
    used_ids: set[str] = set()  # 同一标签对象只返回一次（大小写变体对齐后避免主键冲突）
    for raw in names:
        name = raw.strip().strip("#")
        if not name or name in seen:
            continue
        seen.add(name)
        key = _norm_tag(name)
        tag = norm_map.get(key)
        if tag is None and len(key) >= 2:
            for norm_name, candidate in norm_map.items():
                if len(norm_name) >= 2 and (norm_name in key or key in norm_name):
                    tag = candidate
                    break
        if tag is None:
            tag = Tag(user_id=user_id, name=name)
            session.add(tag)
            await session.flush()
            norm_map[key] = tag
        if tag.id not in used_ids:
            used_ids.add(tag.id)
            tags.append(tag)
    return tags


async def _sync_tags(session: AsyncSession, note: Note, names: list[str] | None) -> list[Tag]:
    """写入关联表并返回最终标签列表（直接操作关联表，不触发关系懒加载）。"""
    tags = await ensure_tags(session, names)
    await session.execute(delete(NoteTag).where(NoteTag.note_id == note.id))
    for tag in tags:
        session.add(NoteTag(note_id=note.id, tag_id=tag.id))
    await session.flush()
    return tags


async def _reload_note(session: AsyncSession, note_id: str) -> Note:
    """重新查询笔记（selectin 预载 tags / knowledge_points，避免懒加载）。"""
    note = (
        await session.execute(select(Note).where(Note.id == note_id))
    ).scalar_one()
    return note


async def create_note(session: AsyncSession, data: NoteCreate, user_id: str = DEFAULT_USER_ID, **source_fields) -> Note:
    note = Note(
        user_id=user_id, title=data.title, content=data.content,
        project_id=data.project_id, **source_fields,
    )
    note.knowledge_points = []
    session.add(note)
    await session.flush()
    tags = await _sync_tags(session, note, data.tags)
    await fts.index_note(session, note.id, note.title, [t.name for t in tags], note.content)
    # 向量索引（失败不影响入库）
    await embedding_service.index_note(session, note.id, note.title, note.content)
    await session.commit()
    return await _reload_note(session, note.id)


async def update_note(session: AsyncSession, note: Note, data: NoteUpdate) -> Note:
    if data.title is not None:
        note.title = data.title
    if data.content is not None:
        note.content = data.content
    if data.project_id is not None:
        note.project_id = data.project_id or None
    tag_names: list[str] | None = None
    if data.tags is not None:
        tags = await _sync_tags(session, note, data.tags)
        tag_names = [t.name for t in tags]
    await session.flush()
    if tag_names is None:
        rows = await session.execute(
            select(Tag.name)
            .join(NoteTag, NoteTag.tag_id == Tag.id)
            .where(NoteTag.note_id == note.id)
        )
        tag_names = [r[0] for r in rows.all()]
    await fts.index_note(session, note.id, note.title, tag_names, note.content)
    await embedding_service.index_note(session, note.id, note.title, note.content)
    await session.commit()
    return await _reload_note(session, note.id)


async def delete_note(session: AsyncSession, note: Note) -> None:
    """软删除：进入回收站，同时移除全文索引与向量。"""
    from app.models.smart import NoteChunk

    note.deleted_at = utcnow()
    await fts.deindex_note(session, note.id)
    await session.execute(delete(NoteChunk).where(NoteChunk.note_id == note.id))
    await session.commit()


async def restore_note(session: AsyncSession, note: Note) -> Note:
    """从回收站恢复：重建全文索引与向量。"""
    note.deleted_at = None
    await session.flush()
    tag_names = [t.name for t in note.tags]
    await fts.index_note(session, note.id, note.title, tag_names, note.content)
    await embedding_service.index_note(session, note.id, note.title, note.content)
    await session.commit()
    return await _reload_note(session, note.id)


async def purge_note(session: AsyncSession, note: Note) -> None:
    """彻底删除（不可恢复）。"""
    await fts.deindex_note(session, note.id)
    from app.models.smart import NoteChunk

    await session.execute(delete(NoteChunk).where(NoteChunk.note_id == note.id))
    await session.delete(note)
    await session.commit()


async def get_note(session: AsyncSession, note_id: str, include_deleted: bool = False) -> Note | None:
    stmt = select(Note).where(Note.id == note_id)
    if not include_deleted:
        stmt = stmt.where(Note.deleted_at.is_(None))
    return (await session.execute(stmt)).scalar_one_or_none()


async def list_notes(
    session: AsyncSession,
    status: str | None = None,
    tag: str | None = None,
    limit: int = 50,
    offset: int = 0,
    user_id: str | None = None,
) -> list[Note]:
    stmt = select(Note)
    if user_id:
        stmt = stmt.where(Note.user_id == user_id)
    stmt = stmt.where(Note.deleted_at.is_(None))
    if status:
        stmt = stmt.where(Note.status == status)
    if tag:
        stmt = (
            stmt.join(NoteTag, NoteTag.note_id == Note.id)
            .join(Tag, Tag.id == NoteTag.tag_id)
            .where(Tag.name == tag)
        )
    stmt = stmt.order_by(Note.updated_at.desc()).limit(limit).offset(offset)
    return list((await session.execute(stmt)).scalars().unique().all())


async def search_notes(session: AsyncSession, query: str, limit: int = 30) -> list[SearchHit]:
    """全文检索：FTS5 命中 + 标签回退。"""
    hits: list[SearchHit] = []
    seen: set[str] = set()
    for note_id, snippet in await fts.search_note_ids(session, query, limit=limit):
        note = await get_note(session, note_id)
        if note is None:
            continue
        seen.add(note.id)
        hits.append(SearchHit(note=NoteSummary.from_note(note), snippet=snippet))

    # FTS 未命中的部分尝试标签匹配（保证输入「#python」这类标签词也可检索）
    if len(hits) < limit:
        tag_stmt = (
            select(Note)
            .join(NoteTag, NoteTag.note_id == Note.id)
            .join(Tag, Tag.id == NoteTag.tag_id)
            .where(Tag.name.ilike(f"%{query.lstrip('#')}%"))
            .limit(limit - len(hits))
        )
        for note in (await session.execute(tag_stmt)).scalars().unique().all():
            if note.id not in seen:
                hits.append(
                    SearchHit(note=NoteSummary.from_note(note), snippet=f"标签命中：{note.title}")
                )
    return hits


async def count_notes(session: AsyncSession, status: str | None = None, user_id: str | None = None) -> int:
    stmt = select(func.count(Note.id))
    if user_id:
        stmt = stmt.where(Note.user_id == user_id)
    if status:
        stmt = stmt.where(Note.status == status)
    return (await session.execute(stmt)).scalar_one()


async def publish_note(session: AsyncSession, note: Note) -> Note:
    note.status = "published"
    await session.flush()
    # 复习联动：为一级知识点建立艾宾浩斯复习计划
    await review_service.ensure_for_note(session, note)
    await session.commit()
    return await _reload_note(session, note.id)
