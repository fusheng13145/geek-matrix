"""阶段十迁移：待办循环任务字段（todos.repeat）。

Revision ID: 0009_phase10_repeat
Revises: 0008_phase9_habits
Create Date: 2026-11-29
"""

from alembic import op

revision = "0009_phase10_repeat"
down_revision = "0008_phase9_habits"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    cols = {r[1] for r in conn.exec_driver_sql("PRAGMA table_info(todos)").fetchall()}
    if "repeat" not in cols:
        conn.exec_driver_sql(
            "ALTER TABLE todos ADD COLUMN repeat VARCHAR(20) DEFAULT 'none'"
        )


def downgrade() -> None:
    conn = op.get_bind()
    try:
        conn.exec_driver_sql("ALTER TABLE todos DROP COLUMN repeat")
    except Exception:  # noqa: BLE001
        pass
