"""阶段九迁移：习惯打卡（habits + habit_checks）。

Revision ID: 0008_phase9_habits
Revises: 0007_phase8_projects
Create Date: 2026-11-29
"""

from alembic import op

revision = "0008_phase9_habits"
down_revision = "0007_phase8_projects"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    conn.exec_driver_sql(
        """
        CREATE TABLE IF NOT EXISTS habits (
            id VARCHAR(36) PRIMARY KEY,
            user_id VARCHAR(36) DEFAULT '',
            name VARCHAR(100) NOT NULL,
            icon VARCHAR(20) DEFAULT '✅',
            color VARCHAR(20) DEFAULT '#4f6ef2',
            sort_order INTEGER DEFAULT 0,
            created_at TIMESTAMP,
            updated_at TIMESTAMP,
            deleted_at TIMESTAMP
        )
        """
    )
    conn.exec_driver_sql(
        """
        CREATE TABLE IF NOT EXISTS habit_checks (
            id VARCHAR(36) PRIMARY KEY,
            user_id VARCHAR(36) DEFAULT '',
            habit_id VARCHAR(36) NOT NULL REFERENCES habits(id) ON DELETE CASCADE,
            check_date DATE NOT NULL,
            created_at TIMESTAMP
        )
        """
    )
    conn.exec_driver_sql(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_habit_check ON habit_checks (habit_id, check_date)"
    )


def downgrade() -> None:
    conn = op.get_bind()
    conn.exec_driver_sql("DROP TABLE IF EXISTS habit_checks")
    conn.exec_driver_sql("DROP TABLE IF EXISTS habits")
