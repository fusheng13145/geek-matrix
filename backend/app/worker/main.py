"""Worker 进程入口：轮询 DB 任务队列并执行（python -m app.worker.main）。"""

import asyncio
import logging

from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import session_scope
from app.core.logging_setup import setup_logging
from app.models.base import JobStatus, utcnow
from app.models.job import Job, load_json
from app.plugins.framework.registry import registry
from app.services.parse_service import enqueue_job
from app.worker.pipeline.cleanup import cleanup_storage
from app.worker.pipeline.parse import process_parse_job
from app.worker.queue import claim_next_job, fail_job, finish_job, recover_stale_jobs

logger = logging.getLogger(__name__)

POLL_INTERVAL_SEC = 2
CLEANUP_INTERVAL_HOURS = 24


async def _startup() -> None:
    settings = get_settings()
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    (settings.storage_dir / "cache").mkdir(parents=True, exist_ok=True)

    async with session_scope() as session:
        await registry.load(session)
        await recover_stale_jobs(session)
    logger.info("Worker 启动完成，开始轮询任务队列")


async def _ensure_periodic_cleanup() -> None:
    """每 24 小时安排一次存储清理（无待执行的清理任务时才入队）。"""
    from datetime import timedelta

    async with session_scope() as session:
        stmt = (
            select(Job)
            .where(Job.type == "cleanup_storage")
            .order_by(Job.finished_at.desc().nullslast())
            .limit(1)
        )
        latest = (await session.execute(stmt)).scalar_one_or_none()
        now = utcnow()
        if latest is not None and latest.finished_at and now - latest.finished_at < timedelta(hours=CLEANUP_INTERVAL_HOURS):
            return
        pending = select(Job).where(
            Job.type == "cleanup_storage", Job.status.in_([JobStatus.PENDING, JobStatus.RUNNING])
        )
        if (await session.execute(pending)).scalars().first() is not None:
            return
        await enqueue_job(session, "cleanup_storage", {}, max_attempts=1)


async def _dispatch(job: Job) -> None:
    payload = load_json(job.payload_json, {}) or {}
    try:
        if job.type == "parse_video":
            await process_parse_job(payload["parse_job_id"])
        elif job.type == "cleanup_storage":
            await cleanup_storage()
        else:
            logger.warning("未知任务类型：%s", job.type)
        async with session_scope() as session:
            fresh = await session.get(Job, job.id)
            if fresh is not None:
                await finish_job(session, fresh)
    except Exception as exc:  # noqa: BLE001
        async with session_scope() as session:
            fresh = await session.get(Job, job.id)
            if fresh is not None:
                await fail_job(session, fresh, exc)


async def main() -> None:
    setup_logging()
    await _startup()
    while True:
        try:
            await _ensure_periodic_cleanup()
            async with session_scope() as session:
                job = await claim_next_job(session)
            if job is None:
                await asyncio.sleep(POLL_INTERVAL_SEC)
                continue
            logger.info("认领任务 %s（type=%s，第 %d 次尝试）", job.id[:8], job.type, job.attempts)
            await _dispatch(job)
        except (KeyboardInterrupt, SystemExit):
            logger.info("Worker 收到退出信号，停止")
            raise
        except Exception:  # noqa: BLE001
            logger.exception("worker 循环异常，5 秒后继续")
            await asyncio.sleep(5)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
