"""初始迁移：全部业务表 + FTS 全文索引 + 默认插件配置种子。

Revision ID: 0001_initial
Revises:
Create Date: 2026-11-29
"""

import json

from alembic import op
import sqlalchemy as sa

from app.models import Base
from app.services.fts import FTS_DDL
from app.plugins.framework.registry import _default_plugins

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def _seed_plugin_configs(conn) -> None:  # noqa: ANN001
    """写入默认插件配置（已存在则跳过）。"""
    for d in _default_plugins():
        conn.execute(
            sa.text(
                "INSERT OR IGNORE INTO plugin_configs "
                "(id, plugin_id, name, plugin_type, enabled, config_json, created_at, updated_at) "
                "VALUES (:id, :pid, :name, :ptype, 1, :cfg, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
            ),
            {
                "id": d["plugin_id"].replace(".", "-"),
                "pid": d["plugin_id"],
                "name": d["name"],
                "ptype": d["plugin_type"],
                "cfg": json.dumps(d["config"], ensure_ascii=False),
            },
        )


def upgrade() -> None:
    # 初始迁移直接以模型元数据建表（与后续增量迁移用 op.* 风格衔接）
    Base.metadata.create_all(bind=op.get_bind())
    conn = op.get_bind()
    conn.exec_driver_sql(FTS_DDL)
    _seed_plugin_configs(conn)


def downgrade() -> None:
    conn = op.get_bind()
    conn.exec_driver_sql("DROP TABLE IF EXISTS notes_fts")
    Base.metadata.drop_all(bind=conn)
