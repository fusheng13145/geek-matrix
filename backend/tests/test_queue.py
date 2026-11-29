"""任务队列逻辑测试：认领 / 失败重试 / 卡死恢复。"""

import asyncio
from datetime import timedelta

import pytest
from sqlalchemy import delete

from app.core.db import session_scope
from app.models.base import JobStatus, utcnow
from app.models.job import Job
from app.worker.queue import claim_next_job, fail_job, finish_job, recover_stale_jobs


@pytest.fixture(autouse=True)
def _clean_jobs():
    """隔离队列测试：清空其他用例遗留的任务（如上传测试入队的解析任务）。"""
    async def _clean():
        async with session_scope() as session:
            await session.execute(delete(Job))
            await session.commit()

    asyncio.run(_clean())
    yield


def _run(coro):
    return asyncio.run(coro)


def _make_job(**kwargs):
    async def _create():
        async with session_scope() as session:
            job = Job(type="test", **kwargs)
            session.add(job)
            await session.commit()
            return job.id

    return _run(_create())


def _load(job_id):
    async def _get():
        async with session_scope() as session:
            fresh = await session.get(Job, job_id)
            await session.refresh(fresh)
            return fresh

    return _run(_get())


def test_claim_and_finish():
    job_id = _make_job()
    job = _load(job_id)

    async def _flow():
        async with session_scope() as session:
            claimed = await claim_next_job(session)
            assert claimed is not None
            assert claimed.status == JobStatus.RUNNING
            assert claimed.attempts == 1
            await finish_job(session, claimed)
        return claimed.id

    done_id = _run(_flow())
    assert done_id == job.id
    assert _load(job_id).status == JobStatus.DONE


def test_fail_then_requeue_then_final_fail():
    job_id = _make_job(max_attempts=2)

    async def _flow():
        async with session_scope() as session:
            job = await claim_next_job(session)
            assert job.id == job_id
            requeued = await fail_job(session, job, "第一次失败")
            assert requeued is True
        # 模拟退避时间已过
        async with session_scope() as session:
            job = await session.get(Job, job_id)
            job.run_at = utcnow()
            await session.commit()
        async with session_scope() as session:
            job = await claim_next_job(session)
            assert job.id == job_id
            requeued = await fail_job(session, job, "第二次失败")
            assert requeued is False

    _run(_flow())
    final = _load(job_id)
    assert final.status == JobStatus.FAILED
    assert final.attempts == 2


def test_recover_stale_jobs():
    async def _create_stale():
        async with session_scope() as session:
            job = Job(
                type="test",
                status=JobStatus.RUNNING,
                claimed_at=utcnow() - timedelta(hours=3),
            )
            session.add(job)
            await session.commit()
            return job.id

    stale_id = _run(_create_stale())

    async def _recover():
        async with session_scope() as session:
            return await recover_stale_jobs(session)

    count = _run(_recover())
    assert count >= 1
    assert _load(stale_id).status == JobStatus.PENDING
