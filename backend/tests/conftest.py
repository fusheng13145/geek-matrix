"""测试环境：临时目录隔离 DB/存储/日志，在导入 app 前设置环境变量。"""

import os
import tempfile
from pathlib import Path

# 必须在导入 app 之前设置
_TMP = Path(tempfile.mkdtemp(prefix="gm-test-"))
os.environ["DB_PATH"] = str(_TMP / "test.db")
os.environ["DATA_DIR"] = str(_TMP / "storage")
os.environ["LOG_DIR"] = str(_TMP / "logs")
os.environ["LOG_LEVEL"] = "WARNING"
os.environ["WHISPER_MODEL_SIZE"] = "tiny"
os.environ["FFMPEG_PATH"] = ""  # 测试不依赖本机 ffmpeg

import pytest
from sqlalchemy import create_engine  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import get_settings  # noqa: E402


@pytest.fixture(scope="session", name="sync_engine")
def _sync_engine():
    settings = get_settings()
    engine = create_engine(settings.database_url_sync)
    from app.models import Base

    Base.metadata.create_all(engine)
    with engine.connect() as conn:
        conn.exec_driver_sql(
            "CREATE VIRTUAL TABLE IF NOT EXISTS notes_fts USING fts5("
            "note_id UNINDEXED, title, tags, content, tokenize='unicode61')"
        )
        conn.commit()
    yield engine
    engine.dispose()


@pytest.fixture()
def client(sync_engine):
    from app.main import app

    with TestClient(app) as c:
        yield c
