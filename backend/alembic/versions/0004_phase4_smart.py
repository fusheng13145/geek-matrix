"""阶段四迁移：向量检索块、艾宾浩斯复习项、闪卡。

Revision ID: 0004_phase4_smart
Revises: 0003_phase3_plugin_logs
Create Date: 2026-11-29
"""

from alembic import op

revision = "0004_phase4_smart"
down_revision = "0003_phase3_plugin_logs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    conn.exec_driver_sql(
        """
        CREATE TABLE IF NOT EXISTS note_chunks (
            id VARCHAR(36) PRIMARY KEY,
            note_id VARCHAR(36) NOT NULL REFERENCES notes(id) ON DELETE CASCADE,
            chunk_index INTEGER NOT NULL DEFAULT 0,
            content TEXT DEFAULT '',
            embedding BLOB,
            dim INTEGER DEFAULT 0,
            created_at TIMESTAMP
        )
        """
    )
    conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_note_chunks_note ON note_chunks (note_id)")
    conn.exec_driver_sql(
        """
        CREATE TABLE IF NOT EXISTS review_items (
            id VARCHAR(36) PRIMARY KEY,
            user_id VARCHAR(36) DEFAULT '',
            knowledge_point_id VARCHAR(36) NOT NULL,
            note_id VARCHAR(36) NOT NULL,
            interval_stage INTEGER NOT NULL DEFAULT 0,
            due_date DATE NOT NULL,
            last_result VARCHAR(10) DEFAULT '',
            status VARCHAR(20) NOT NULL DEFAULT 'active',
            created_at TIMESTAMP,
            updated_at TIMESTAMP
        )
        """
    )
    conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_review_items_due ON review_items (status, due_date)")
    conn.exec_driver_sql(
        """
        CREATE TABLE IF NOT EXISTS flashcards (
            id VARCHAR(36) PRIMARY KEY,
            user_id VARCHAR(36) DEFAULT '',
            note_id VARCHAR(36) NOT NULL REFERENCES notes(id) ON DELETE CASCADE,
            front TEXT DEFAULT '',
            back TEXT DEFAULT '',
            sort_order INTEGER DEFAULT 0,
            created_at TIMESTAMP
        )
        """
    )
    conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_flashcards_note ON flashcards (note_id)")


def downgrade() -> None:
    conn = op.get_bind()
    conn.exec_driver_sql("DROP TABLE IF EXISTS flashcards")
    conn.exec_driver_sql("DROP TABLE IF EXISTS review_items")
    conn.exec_driver_sql("DROP TABLE IF EXISTS note_chunks")
