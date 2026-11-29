"""向量索引与语义检索：笔记切块 → bge-m3 向量 → 余弦检索 / RAG 上下文。

个人规模（数千块以内）用 numpy 全量余弦即可毫秒级返回；
规模增长后可平滑升级 sqlite-vec（向量列结构已兼容）。
"""

import logging

import numpy as np
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.note import Note
from app.models.smart import NoteChunk
from app.plugins.ai.embedding import EmbeddingClient, EmbeddingError
from app.plugins.framework.registry import registry

logger = logging.getLogger(__name__)


def chunk_content(title: str, content: str, chunk_chars: int = 500, overlap: int = 80) -> list[str]:
    """按 Markdown 标题分段聚合为检索块（标题拼进块内提升检索质量）。"""
    import re

    text = re.sub(r"\n{3,}", "\n\n", (content or "")).strip()
    if not text:
        return []
    # 以二级/三级标题切段，保住语义边界
    sections = re.split(r"\n(?=#{2,3}\s)", text)
    chunks: list[str] = []
    current = title.strip()
    for section in sections:
        section = section.strip()
        if not section:
            continue
        candidate = f"{current}\n{section}" if current else section
        if len(candidate) <= chunk_chars or not current:
            current = candidate
            continue
        chunks.append(current)
        # 带上少量尾部重叠
        tail = current[-overlap:] if overlap > 0 and len(current) > overlap else ""
        current = f"{tail}\n{section}" if tail else section
    if current:
        chunks.append(current)
    # 超长块硬切
    final: list[str] = []
    for chunk in chunks:
        while len(chunk) > chunk_chars * 2:
            final.append(chunk[:chunk_chars])
            chunk = chunk[chunk_chars - overlap if chunk_chars > overlap else chunk_chars :]
        final.append(chunk)
    return [c.strip() for c in final if c.strip()]


def _vec_to_blob(vec: list[float]) -> bytes:
    return np.asarray(vec, dtype=np.float32).tobytes()


def _blob_to_vec(blob: bytes, dim: int) -> np.ndarray:
    return np.frombuffer(blob, dtype=np.float32)


async def index_note(session: AsyncSession, note_id: str, title: str, content: str) -> int:
    """重建单篇笔记的向量索引（先删后插）。失败不抛出，返回 -1。"""
    try:
        cfg = registry.get_config("ai.embedding")
        chunks = chunk_content(
            title, content,
            int(cfg.get("chunk_chars", 500)),
            int(cfg.get("chunk_overlap", 80)),
        )
        await session.execute(delete(NoteChunk).where(NoteChunk.note_id == note_id))
        if not chunks:
            return 0
        vectors = await EmbeddingClient().embed(chunks)
        for i, (c, v) in enumerate(zip(chunks, vectors)):
            session.add(
                NoteChunk(
                    note_id=note_id,
                    chunk_index=i,
                    content=c,
                    embedding=_vec_to_blob(v),
                    dim=len(v),
                )
            )
        await session.flush()
        return len(chunks)
    except EmbeddingError as exc:
        logger.warning("笔记 %s 向量索引失败（不影响入库）：%s", note_id[:8], exc)
        return -1


async def semantic_search(session: AsyncSession, query: str, k: int = 8) -> list[dict]:
    """语义检索：返回 [{note_id, title, chunk, score}]，按相似度降序。"""
    query_vec = np.asarray((await EmbeddingClient().embed([query]))[0], dtype=np.float32)
    rows = (
        await session.execute(
            select(NoteChunk, Note)
            .join(Note, Note.id == NoteChunk.note_id)
            .where(NoteChunk.embedding.isnot(None), Note.deleted_at.is_(None))
        )
    ).all()
    if not rows:
        return []

    ids, mats = [], []
    for chunk, _note in rows:
        if not chunk.embedding or chunk.dim != query_vec.shape[0]:
            continue
        ids.append((chunk.note_id, chunk.content))
        mats.append(_blob_to_vec(chunk.embedding, chunk.dim))
    if not mats:
        return []
    matrix = np.stack(mats)
    # 余弦相似度
    norm = np.linalg.norm(matrix, axis=1) * np.linalg.norm(query_vec)
    norm[norm == 0] = 1e-9
    scores = (matrix @ query_vec) / norm
    top = np.argsort(scores)[::-1][:k]

    note_ids = {ids[i][0] for i in top}
    notes = {
        n.id: n.title
        for n in (await session.execute(select(Note).where(Note.id.in_(note_ids)))).scalars()
    }
    return [
        {
            "note_id": ids[i][0],
            "title": notes.get(ids[i][0], "(已删除)"),
            "chunk": ids[i][1],
            "score": round(float(scores[i]), 4),
        }
        for i in top
    ]
