"""阶段三迁移：插件调用日志表 + 更新本地导入插件显示名。

Revision ID: 0003_phase3_plugin_logs
Revises: 0002_phase2_dedupe_ocr
Create Date: 2026-11-29
"""

from alembic import op

revision = "0003_phase3_plugin_logs"
down_revision = "0002_phase2_dedupe_ocr"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    conn.exec_driver_sql(
        """
        CREATE TABLE IF NOT EXISTS plugin_invocations (
            id VARCHAR(36) PRIMARY KEY,
            plugin_id VARCHAR(100) NOT NULL,
            success INTEGER NOT NULL DEFAULT 1,
            duration_ms INTEGER NOT NULL DEFAULT 0,
            error TEXT DEFAULT '',
            created_at TIMESTAMP
        )
        """
    )
    conn.exec_driver_sql(
        "CREATE INDEX IF NOT EXISTS ix_plugin_invocations_plugin ON plugin_invocations (plugin_id, created_at)"
    )
    conn.exec_driver_sql(
        "UPDATE plugin_configs SET name='本地文件导入（视频/音频/文档）' WHERE plugin_id='source.local_video' AND name='本地视频/音频导入'"
    )


def downgrade() -> None:
    conn = op.get_bind()
    conn.exec_driver_sql("DROP TABLE IF EXISTS plugin_invocations")
