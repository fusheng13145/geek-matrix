"""阶段二迁移：parse_jobs 增加 content_hash（导入去重）与 ocr_text（画面文字）。

Revision ID: 0002_phase2_dedupe_ocr
Revises: 0001_initial
Create Date: 2026-11-29
"""

from alembic import op

revision = "0002_phase2_dedupe_ocr"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    # SQLite 直接 ALTER TABLE ADD COLUMN
    cols = {r[1] for r in conn.exec_driver_sql("PRAGMA table_info(parse_jobs)").fetchall()}
    if "content_hash" not in cols:
        conn.exec_driver_sql("ALTER TABLE parse_jobs ADD COLUMN content_hash VARCHAR(64)")
        conn.exec_driver_sql(
            "CREATE INDEX IF NOT EXISTS ix_parse_jobs_content_hash ON parse_jobs (content_hash)"
        )
    if "ocr_text" not in cols:
        conn.exec_driver_sql("ALTER TABLE parse_jobs ADD COLUMN ocr_text TEXT DEFAULT ''")


def downgrade() -> None:
    # SQLite 3.35+ 支持 DROP COLUMN
    conn = op.get_bind()
    conn.exec_driver_sql("DROP INDEX IF EXISTS ix_parse_jobs_content_hash")
    try:
        conn.exec_driver_sql("ALTER TABLE parse_jobs DROP COLUMN content_hash")
        conn.exec_driver_sql("ALTER TABLE parse_jobs DROP COLUMN ocr_text")
    except Exception:  # noqa: BLE001 旧版 SQLite 不支持 DROP COLUMN 时忽略降级
        pass
