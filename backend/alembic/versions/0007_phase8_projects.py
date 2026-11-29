"""阶段八迁移：项目管理（projects 表 + 待办/日程/笔记关联字段）。

Revision ID: 0007_phase8_projects
Revises: 0006_phase6_soft_delete
Create Date: 2026-11-29
"""

from alembic import op

revision = "0007_phase8_projects"
down_revision = "0006_phase6_soft_delete"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    conn.exec_driver_sql(
        """
        CREATE TABLE IF NOT EXISTS projects (
            id VARCHAR(36) PRIMARY KEY,
            user_id VARCHAR(36) DEFAULT '',
            name VARCHAR(200) NOT NULL,
            description TEXT DEFAULT '',
            status VARCHAR(20) NOT NULL DEFAULT 'active',
            tech_stack TEXT DEFAULT '[]',
            repo_url VARCHAR(500) DEFAULT '',
            local_path VARCHAR(500) DEFAULT '',
            start_date DATE,
            created_at TIMESTAMP,
            updated_at TIMESTAMP,
            deleted_at TIMESTAMP
        )
        """
    )
    conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_projects_status ON projects (user_id, status)")

    for table in ("todos", "events", "notes"):
        cols = {r[1] for r in conn.exec_driver_sql(f"PRAGMA table_info({table})").fetchall()}
        if "project_id" not in cols:
            conn.exec_driver_sql(
                f"ALTER TABLE {table} ADD COLUMN project_id VARCHAR(36) "
                f"REFERENCES projects(id) ON DELETE SET NULL"
            )
            conn.exec_driver_sql(
                f"CREATE INDEX IF NOT EXISTS ix_{table}_project ON {table} (project_id)"
            )


def downgrade() -> None:
    conn = op.get_bind()
    for table in ("todos", "events", "notes"):
        try:
            conn.exec_driver_sql(f"DROP INDEX IF EXISTS ix_{table}_project")
            conn.exec_driver_sql(f"ALTER TABLE {table} DROP COLUMN project_id")
        except Exception:  # noqa: BLE001 旧版 SQLite 忽略
            pass
    conn.exec_driver_sql("DROP TABLE IF EXISTS projects")
