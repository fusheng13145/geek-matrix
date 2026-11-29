"""用户模型（阶段五多用户）。"""

from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, PkMixin, utcnow


class User(Base, PkMixin):
    __tablename__ = "users"

    username: Mapped[str] = mapped_column(String(50), index=True)
    # PBKDF2-SHA256(password + salt)，格式：salt_hex$hash_hex
    password_hash: Mapped[str] = mapped_column(String(200), default="")
    display_name: Mapped[str] = mapped_column(String(100), default="")
    created_at: Mapped[Optional[datetime]] = mapped_column(DateTime, default=utcnow)

    __table_args__ = (UniqueConstraint("username", name="uq_users_username"),)
