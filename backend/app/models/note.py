"""知识库：笔记 / 标签 / 双向关联 / 知识点。"""

from datetime import datetime

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, PkMixin, SoftDeleteMixin, TimestampMixin, UserMixin


class Note(Base, PkMixin, TimestampMixin, UserMixin, SoftDeleteMixin):
    __tablename__ = "notes"

    title: Mapped[str] = mapped_column(String(300), default="")
    content: Mapped[str] = mapped_column(Text, default="")
    # draft：解析产出待确认 / published：确认入库
    status: Mapped[str] = mapped_column(String(20), default="draft", index=True)

    # 视频来源信息（本地手动创建的笔记为空）
    source_type: Mapped[str] = mapped_column(String(30), default="")  # local_video / douyin / ...
    source_url: Mapped[str] = mapped_column(String(500), default="")
    author: Mapped[str] = mapped_column(String(100), default="")
    duration_sec: Mapped[int] = mapped_column(Integer, default=0)
    # 关联项目（可空）
    project_id: Mapped[str | None] = mapped_column(
        String(36), nullable=True, index=True
    )

    tags: Mapped[list["Tag"]] = relationship(
        secondary="note_tags", lazy="selectin", order_by="Tag.name"
    )
    knowledge_points: Mapped[list["KnowledgePoint"]] = relationship(
        back_populates="note", cascade="all, delete-orphan", lazy="selectin",
        order_by="KnowledgePoint.sort_order",
    )


class NoteTag(Base):
    """笔记-标签关联表。"""

    __tablename__ = "note_tags"

    note_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("notes.id", ondelete="CASCADE"), primary_key=True
    )
    tag_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True
    )


class Tag(Base, PkMixin, TimestampMixin, UserMixin):
    __tablename__ = "tags"

    name: Mapped[str] = mapped_column(String(50), index=True)

    __table_args__ = (UniqueConstraint("user_id", "name", name="uq_tags_user_name"),)


class KnowledgePoint(Base, PkMixin, TimestampMixin, UserMixin):
    __tablename__ = "knowledge_points"

    note_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("notes.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(300), default="")
    content: Mapped[str] = mapped_column(Text, default="")
    # 1/2/3 级知识点
    level: Mapped[int] = mapped_column(Integer, default=1)
    # 对应视频时间（秒）；本地手动笔记为 None
    start_time: Mapped[int | None] = mapped_column(Integer, nullable=True)
    end_time: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 同级排序
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    note: Mapped[Note] = relationship(back_populates="knowledge_points")

    __table_args__ = (Index("ix_kp_note_level", "note_id", "level"),)
