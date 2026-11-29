"""模型基类：统一主键/时间戳，预留 user_id 支撑后续多用户。"""

import uuid
from datetime import datetime, timezone
from enum import StrEnum

from sqlalchemy import DateTime, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def new_uuid() -> str:
    return str(uuid.uuid4())


class Base(DeclarativeBase):
    pass


class PkMixin:
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class SoftDeleteMixin:
    """回收站软删除：NULL=未删除，删除时间非空表示在回收站中。"""

    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, default=None)


class UserMixin:
    """多用户预留字段：MVP 阶段固定默认用户。"""

    user_id: Mapped[str] = mapped_column(String(36), default=lambda: "", index=True)


class JobStatus(StrEnum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    DONE = "DONE"
    FAILED = "FAILED"


class ParseStatus(StrEnum):
    PENDING = "PENDING"
    EXTRACTING = "EXTRACTING"  # 内容落盘/音频提取
    TRANSCRIBING = "TRANSCRIBING"  # ASR 语音转写
    ANALYZING = "ANALYZING"  # AI 知识点解析
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
