"""阶段五迁移：用户表 + 默认用户种子（归属既有数据）。

Revision ID: 0005_phase5_users
Revises: 0004_phase4_smart
Create Date: 2026-11-29
"""

from alembic import op

revision = "0005_phase5_users"
down_revision = "0004_phase4_smart"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    conn.exec_driver_sql(
        """
        CREATE TABLE IF NOT EXISTS users (
            id VARCHAR(36) PRIMARY KEY,
            username VARCHAR(50) NOT NULL,
            password_hash VARCHAR(200) DEFAULT '',
            display_name VARCHAR(100) DEFAULT '',
            created_at TIMESTAMP
        )
        """
    )
    conn.exec_driver_sql(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_users_username ON users (username)"
    )
    # 既有数据的归属用户（与代码中的 DEFAULT_USER_ID 一致）
    conn.exec_driver_sql(
        """
        INSERT OR IGNORE INTO users (id, username, password_hash, display_name, created_at)
        VALUES ('00000000-0000-0000-0000-000000000001', 'local', '', '本机用户', CURRENT_TIMESTAMP)
        """
    )


def downgrade() -> None:
    conn = op.get_bind()
    conn.exec_driver_sql("DROP TABLE IF EXISTS users")
