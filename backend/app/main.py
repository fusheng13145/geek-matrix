"""极客矩阵后端主服务（FastAPI）。启动前需完成 alembic upgrade head。"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import inspect

from app.api import api_router
from app.core.config import get_settings
from app.core.db import engine, session_scope
from app.core.logging_setup import setup_logging
from app.plugins.framework.registry import registry

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    setup_logging()
    settings = get_settings()

    for sub in ("videos", "audio", "transcripts", "cache"):
        (settings.storage_dir / sub).mkdir(parents=True, exist_ok=True)

    def _has_tables(sync_conn) -> bool:  # noqa: ANN001
        return inspect(sync_conn).has_table("todos")

    async with engine.begin() as conn:
        ready = await conn.run_sync(_has_tables)
    if not ready:
        raise RuntimeError("数据库尚未初始化，请先运行：alembic upgrade head（在 backend 目录）")

    async with session_scope() as session:
        await registry.load(session)

    from app.core.media import find_ffmpeg

    if find_ffmpeg() is None:
        logger.warning("未检测到 FFmpeg，视频解析将无法运行；请安装或设置 FFMPEG_PATH")

    logger.info("极客矩阵后端启动完成：http://%s:%d", settings.host, settings.port)
    yield
    await engine.dispose()


app = FastAPI(title="极客矩阵 API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)


@app.get("/api/health")
async def health():
    return {"ok": True, "service": "geek-matrix"}
