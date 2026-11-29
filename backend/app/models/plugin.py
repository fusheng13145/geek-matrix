"""插件配置与调用日志。"""

from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, PkMixin, TimestampMixin, new_uuid, utcnow


class PluginConfig(Base, PkMixin, TimestampMixin):
    __tablename__ = "plugin_configs"

    # 插件唯一标识：source.local_video / ai.llm / ai.asr / ...
    plugin_id: Mapped[str] = mapped_column(String(100), index=True)
    name: Mapped[str] = mapped_column(String(100), default="")
    # source / ai / tool
    plugin_type: Mapped[str] = mapped_column(String(20), default="source")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    # 参数 JSON（API 密钥等敏感信息也在此，MVP 本地单用户不做加密）
    config_json: Mapped[str] = mapped_column(Text, default="{}")

    __table_args__ = (UniqueConstraint("plugin_id", name="uq_plugin_configs_id"),)


class PluginInvocation(Base):
    """插件调用日志：成功率 / 耗时统计与异常排查。"""

    __tablename__ = "plugin_invocations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    plugin_id: Mapped[str] = mapped_column(String(100), index=True)
    success: Mapped[bool] = mapped_column(Integer, default=1)  # SQLite 无原生 bool
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[Optional[datetime]] = mapped_column(DateTime, default=utcnow, index=True)
