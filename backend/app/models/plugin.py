"""插件配置：统一存储插件启用状态与参数，支持热更新。"""

from sqlalchemy import Boolean, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, PkMixin, TimestampMixin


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
