"""极客矩阵后端主服务（FastAPI）。启动前需完成 alembic upgrade head。"""

import logging
import sys
from pathlib import Path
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
        # 自动初始化（桌面版首启 / 未跑迁移的新环境），与 Alembic 兼容
        from app.core.dbinit import init_database_sync

        await conn.run_sync(init_database_sync)
        logger.info("检测到空数据库，已自动完成建表与默认配置初始化")

    async with session_scope() as session:
        await registry.load(session)

    from app.core.media import find_ffmpeg

    if find_ffmpeg() is None:
        logger.warning("未检测到 FFmpeg，视频解析将无法运行；请安装或设置 FFMPEG_PATH")

    logger.info("极客矩阵后端启动完成：http://%s:%d", settings.host, settings.port)

    # 桌面版冒烟验证：服务就绪即写结果并整体退出
    import os as _os

    if _os.getenv("GM_SMOKE") == "1":
        import threading as _threading

        from app.core.config import FROZEN, BASE_DIR

        out = (Path(sys.executable).resolve().parent if FROZEN else BASE_DIR) / "desktop-smoke-result.txt"
        out.write_text(f"DESKTOP_SMOKE_OK port={settings.port}", encoding="utf-8")
        logger.info("冒烟验证结果已写入：%s", out)
        _threading.Timer(0.5, lambda: _os._exit(0)).start()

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

# 前端构建产物存在时由后端直接托管（桌面版/单端口部署；API 路由优先匹配）
_frontend_dir = get_settings().resolved_frontend_dist
if _frontend_dir.exists():
    from fastapi.staticfiles import StaticFiles

    app.mount("/", StaticFiles(directory=str(_frontend_dir), html=True), name="frontend")


@app.get("/api/health")
async def health():
    return {"ok": True, "service": "geek-matrix"}
