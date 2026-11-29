"""阶段六迁移：笔记/待办/日程软删除字段（回收站）。

Revision ID: 0006_phase6_soft_delete
Revises: 0005_phase5_users
Create Date: 2026-11-29
"""

from alembic import op

revision = "0006_phase6_soft_delete"
down_revision = "0005_phase5_users"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    for table in ("notes", "todos", "events"):
        cols = {r[1] for r in conn.exec_driver_sql(f"PRAGMA table_info({table})").fetchall()}
        if "deleted_at" not in cols:
            conn.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN deleted_at TIMESTAMP")


def downgrade() -> None:
    conn = op.get_bind()
    for table in ("notes", "todos", "events"):
        try:
            conn.exec_driver_sql(f"ALTER TABLE {table} DROP COLUMN deleted_at")
        except Exception:  # noqa: BLE001 旧版 SQLite 忽略
            pass
