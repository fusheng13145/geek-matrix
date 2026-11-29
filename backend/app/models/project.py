"""项目模型：统一管理开发项目与关联工作项。"""

from datetime import date, datetime
from typing import Optional

from sqlalchemy import Date, DateTime, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, PkMixin, SoftDeleteMixin, TimestampMixin, UserMixin, utcnow


class Project(Base, PkMixin, TimestampMixin, UserMixin, SoftDeleteMixin):
    __tablename__ = "projects"

    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    # active 进行中 / completed 已完成 / archived 已归档
    status: Mapped[str] = mapped_column(String(20), default="active", index=True)
    # 技术栈 JSON 数组字符串，如 ["Python","FastAPI"]
    tech_stack: Mapped[str] = mapped_column(Text, default="[]")
    repo_url: Mapped[str] = mapped_column(String(500), default="")
    local_path: Mapped[str] = mapped_column(String(500), default="")
    start_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    created_at: Mapped[Optional[datetime]] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime, default=utcnow, onupdate=utcnow
    )
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    __table_args__ = (UniqueConstraint("user_id", "name", name="uq_projects_user_name"),)
