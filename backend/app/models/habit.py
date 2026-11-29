"""习惯打卡模型。"""

from datetime import date, datetime
from typing import Optional

from sqlalchemy import Date, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, PkMixin, SoftDeleteMixin, TimestampMixin, UserMixin, new_uuid, utcnow


class Habit(Base, PkMixin, TimestampMixin, UserMixin, SoftDeleteMixin):
    __tablename__ = "habits"

    name: Mapped[str] = mapped_column(String(100))
    icon: Mapped[str] = mapped_column(String(20), default="✅")
    color: Mapped[str] = mapped_column(String(20), default="#4f6ef2")
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


class HabitCheck(Base):
    __tablename__ = "habit_checks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(String(36), default="")
    habit_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("habits.id", ondelete="CASCADE"), index=True
    )
    check_date: Mapped[date] = mapped_column(Date, index=True)
    created_at: Mapped[Optional[datetime]] = mapped_column(DateTime, default=utcnow)

    __table_args__ = (UniqueConstraint("habit_id", "check_date", name="uq_habit_check_date"),)
