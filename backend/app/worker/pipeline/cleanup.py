"""存储生命周期清理：原始视频 7 天、中间产物（音频/转写）3 天，笔记在库中永久留存。"""

import logging
import shutil
import time
from pathlib import Path

from app.core.config import get_settings

logger = logging.getLogger(__name__)


def _age_days(path: Path) -> float:
    return max(0.0, (time.time() - path.stat().st_mtime) / 86400)


def _remove(path: Path) -> None:
    try:
        if path.is_dir():
            shutil.rmtree(path, ignore_errors=True)
        else:
            path.unlink(missing_ok=True)
    except OSError:
        logger.warning("清理失败：%s", path, exc_info=True)


async def cleanup_storage() -> dict:
    settings = get_settings()
    storage = settings.storage_dir
    removed = 0

    jobs: dict[str, dict[str, Path]] = {}

    videos_dir = storage / "videos"
    if videos_dir.is_dir():
        for job_dir in videos_dir.iterdir():
            if not job_dir.is_dir():
                continue
            files = [f for f in job_dir.iterdir() if f.is_file()]
            if not files:
                continue
            newest = max(files, key=lambda f: f.stat().st_mtime)
            if _age_days(newest) > settings.retain_video_days:
                _remove(job_dir)
                removed += 1
            else:
                jobs[job_dir.name] = {"video": newest}

    for sub, days_key in (("audio", "retain_middle_days"), ("transcripts", "retain_middle_days")):
        d = storage / sub
        if not d.is_dir():
            continue
        for f in d.iterdir():
            if f.is_file() and _age_days(f) > settings.retain_middle_days:
                _remove(f)
                removed += 1

    (storage / "cache").mkdir(parents=True, exist_ok=True)
    logger.info("存储清理完成，删除 %d 个过期项", removed)
    return {"removed": removed}
