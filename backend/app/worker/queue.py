"""DB 任务队列：认领 / 完成 / 失败重试（指数退避）/ 卡死任务恢复。"""

import logging
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.base import JobStatus, utcnow
from app.models.job import Job

logger = logging.getLogger(__name__)

CLAIM_BACKOFF_SEC = 30
STALE_RUNNING_HOURS = 2


async def claim_next_job(session: AsyncSession) -> Job | None:
    """认领一个到期任务（单 worker 场景，乐观更新即可）。"""
    stmt = (
        select(Job)
        .where(Job.status == JobStatus.PENDING, Job.run_at <= utcnow())
        .order_by(Job.run_at)
        .limit(1)
    )
    job = (await session.execute(stmt)).scalar_one_or_none()
    if job is None:
        return None
    job.status = JobStatus.RUNNING
    job.claimed_at = utcnow()
    job.attempts += 1
    await session.commit()
    return job


async def finish_job(session: AsyncSession, job: Job) -> None:
    job.status = JobStatus.DONE
    job.finished_at = utcnow()
    job.last_error = ""
    await session.commit()


async def fail_job(session: AsyncSession, job: Job, error: str) -> bool:
    """失败处理：未超最大尝试次数则退避重试（返回 True 表示已重新入队）。"""
    job.last_error = str(error)[:2000]
    if job.attempts < job.max_attempts:
        job.status = JobStatus.PENDING
        job.run_at = utcnow() + timedelta(seconds=CLAIM_BACKOFF_SEC * job.attempts)
        await session.commit()
        logger.warning("任务 %s 第 %d 次失败，%d 秒后重试：%s", job.id, job.attempts, CLAIM_BACKOFF_SEC * job.attempts, job.last_error)
        return True
    job.status = JobStatus.FAILED
    job.finished_at = utcnow()
    await session.commit()
    logger.error("任务 %s 最终失败：%s", job.id, job.last_error)
    return False


async def recover_stale_jobs(session: AsyncSession) -> int:
    """worker 启动时恢复卡在 RUNNING 的任务（上次进程异常退出）。"""
    cutoff = utcnow() - timedelta(hours=STALE_RUNNING_HOURS)
    stmt = select(Job).where(Job.status == JobStatus.RUNNING, Job.claimed_at < cutoff)
    stale = list((await session.execute(stmt)).scalars())
    for job in stale:
        job.status = JobStatus.PENDING
        job.run_at = utcnow()
    await session.commit()
    if stale:
        logger.warning("恢复 %d 个卡死任务重新入队", len(stale))
    return len(stale)


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")
