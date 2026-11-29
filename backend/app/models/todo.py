"""待办清单。"""

from datetime import datetime
from enum import StrEnum

from sqlalchemy import DateTime, Enum, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, PkMixin, SoftDeleteMixin, TimestampMixin, UserMixin, utcnow


class TodoPriority(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class Todo(Base, PkMixin, TimestampMixin, UserMixin, SoftDeleteMixin):
    __tablename__ = "todos"

    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    priority: Mapped[str] = mapped_column(
        Enum(TodoPriority, values_callable=lambda e: [i.value for i in e]),
        default=TodoPriority.MEDIUM,
    )
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)  # pending / done
    due_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    # 来源：manual 手动 / parse 视频解析 / review 复习联动（阶段四）
    source: Mapped[str] = mapped_column(String(20), default="manual")
    source_ref: Mapped[str] = mapped_column(String(100), default="")
    # 关联项目（可空）
    project_id: Mapped[str | None] = mapped_column(
        String(36), nullable=True, index=True
    )
    # 循环规则：none 不循环 / daily 每天 / weekly 每周（完成后自动续期）
    repeat: Mapped[str] = mapped_column(String(20), default="none")
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    __table_args__ = (Index("ix_todos_status_due", "status", "due_at"),)
