"""阶段四模型：向量检索块 / 艾宾浩斯复习项 / 闪卡。"""

from datetime import date, datetime
from typing import Optional

from sqlalchemy import BLOB, Date, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, PkMixin, TimestampMixin, UserMixin, new_uuid, utcnow


class NoteChunk(Base):
    """笔记向量块：语义检索与 RAG 的最小检索单元。"""

    __tablename__ = "note_chunks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    note_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("notes.id", ondelete="CASCADE"), index=True
    )
    chunk_index: Mapped[int] = mapped_column(Integer, default=0)
    content: Mapped[str] = mapped_column(Text, default="")
    # float32 数组字节（numpy tobytes），dim 记录向量维度
    embedding: Mapped[Optional[bytes]] = mapped_column(BLOB, nullable=True)
    dim: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[Optional[datetime]] = mapped_column(DateTime, default=utcnow)


class ReviewItem(Base, UserMixin):
    """艾宾浩斯复习项：间隔 1/2/4/7/15 天，答错重置为 1 天。"""

    __tablename__ = "review_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    knowledge_point_id: Mapped[str] = mapped_column(String(36), index=True)
    note_id: Mapped[str] = mapped_column(String(36), index=True)
    # 0..4 对应间隔序列第几阶段
    interval_stage: Mapped[int] = mapped_column(Integer, default=0)
    due_date: Mapped[date] = mapped_column(Date, index=True)
    last_result: Mapped[str] = mapped_column(String(10), default="")  # pass / fail
    status: Mapped[str] = mapped_column(String(20), default="active", index=True)  # active / done

    created_at: Mapped[Optional[datetime]] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime, default=utcnow, onupdate=utcnow
    )


class Flashcard(Base, UserMixin):
    """闪卡：知识点 → 正面（问题）/ 背面（答案）。"""

    __tablename__ = "flashcards"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    note_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("notes.id", ondelete="CASCADE"), index=True
    )
    front: Mapped[str] = mapped_column(Text, default="")
    back: Mapped[str] = mapped_column(Text, default="")
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[Optional[datetime]] = mapped_column(DateTime, default=utcnow)

    __table_args__ = (Index("ix_flashcards_note_order", "note_id", "sort_order"),)
