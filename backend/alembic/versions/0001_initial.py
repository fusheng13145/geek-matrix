"""初始迁移：全部业务表 + FTS 全文索引 + 默认插件配置种子。

Revision ID: 0001_initial
Revises:
Create Date: 2026-11-29
"""

from alembic import op
import sqlalchemy as sa

from app.core.dbinit import _seed_plugin_configs, init_database_sync
from app.models import Base

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 初始迁移：以模型元数据建表 + FTS + 默认插件种子（与自动初始化共用实现）
    init_database_sync(op.get_bind())


def downgrade() -> None:
    conn = op.get_bind()
    conn.exec_driver_sql("DROP TABLE IF EXISTS notes_fts")
    Base.metadata.drop_all(bind=conn)
