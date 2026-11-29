"""解析任务服务：任务创建 / 详情视图 / 重试 / 行动点联动（转待办、转日程）。"""

import json
import re
import uuid
from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import DEFAULT_USER_ID, get_settings
from app.models.base import ParseStatus
from app.models.job import Job, JobStatus, ParseJob, load_json
from app.models.note import Note
from app.models.todo import Todo, TodoPriority
from app.models.event import Event
from app.schemas.parse import ActionItemOut, ParseJobDetailOut


def _parse_ts(raw: str | None) -> datetime | None:
    if not raw:
        return None
    return datetime.fromisoformat(raw)


async def enqueue_job(session: AsyncSession, job_type: str, payload: dict, max_attempts: int = 2) -> Job:
    job = Job(type=job_type, payload_json=json.dumps(payload, ensure_ascii=False), max_attempts=max_attempts)
    session.add(job)
    await session.flush()
    return job


async def create_local_video_job(session: AsyncSession, file_path: str, title: str, content_hash: str = "", user_id: str = DEFAULT_USER_ID) -> ParseJob:
    parse_job = ParseJob(
        user_id=user_id,
        source_type="local_video",
        title=title,
        file_path=file_path,
        content_hash=content_hash,
        status=ParseStatus.PENDING,
    )
    session.add(parse_job)
    await session.flush()
    await enqueue_job(session, "parse_video", {"parse_job_id": parse_job.id})
    await session.commit()
    return parse_job


async def create_url_job(
    session: AsyncSession, url: str, source_type: str, user_id: str = DEFAULT_USER_ID, title: str = ""
) -> ParseJob:
    """URL 导入（抖音等平台插件），内容下载由 pipeline 阶段 1 完成。

    source_type 统一存短名（plugin_id 去掉 "source." 前缀），与 local_video 等保持一致。
    """
    parse_job = ParseJob(
        user_id=user_id,
        source_type=source_type.removeprefix("source."),
        source_url=url,
        title=title,
        status=ParseStatus.PENDING,
    )
    session.add(parse_job)
    await session.flush()
    await enqueue_job(session, "parse_video", {"parse_job_id": parse_job.id})
    await session.commit()
    return parse_job


async def find_by_url(session: AsyncSession, url: str) -> ParseJob | None:
    """链接去重：同链接未失败的任务视为已导入。"""
    stmt = (
        select(ParseJob)
        .where(ParseJob.source_url == url, ParseJob.status != ParseStatus.FAILED)
        .order_by(ParseJob.created_at.desc())
        .limit(1)
    )
    return (await session.execute(stmt)).scalar_one_or_none()


async def find_completed_by_hash(session: AsyncSession, content_hash: str) -> ParseJob | None:
    """哈希去重：相同内容且已完成的任务（可直接复用其结果）。"""
    if not content_hash:
        return None
    stmt = (
        select(ParseJob)
        .where(
            ParseJob.content_hash == content_hash,
            ParseJob.status == ParseStatus.COMPLETED,
            ParseJob.result_note_id.isnot(None),
        )
        .order_by(ParseJob.created_at.desc())
        .limit(1)
    )
    return (await session.execute(stmt)).scalar_one_or_none()


async def get_parse_job(session: AsyncSession, job_id: str) -> ParseJob | None:
    return (await session.execute(select(ParseJob).where(ParseJob.id == job_id))).scalar_one_or_none()


async def list_parse_jobs(session: AsyncSession, limit: int = 30, user_id: str | None = None) -> list[ParseJob]:
    stmt = select(ParseJob)
    if user_id:
        stmt = stmt.where(ParseJob.user_id == user_id)
    stmt = stmt.order_by(ParseJob.created_at.desc()).limit(limit)
    return list((await session.execute(stmt)).scalars().all())


async def retry_parse_job(session: AsyncSession, parse_job: ParseJob) -> ParseJob:
    """手动重试：重置状态、清空错误，重新入队（pipeline 按产物断点续传）。"""
    parse_job.status = ParseStatus.PENDING
    parse_job.error_msg = ""
    await enqueue_job(session, "parse_video", {"parse_job_id": parse_job.id})
    await session.commit()
    await session.refresh(parse_job)
    return parse_job


async def delete_parse_job(session: AsyncSession, parse_job: ParseJob) -> None:
    """删除解析任务记录及其排队中的队列任务（不删笔记与产物文件）。"""
    await session.execute(
        delete(Job).where(Job.type == "parse_video", Job.status == JobStatus.PENDING,
                          Job.payload_json.contains(parse_job.id))
    )
    await session.delete(parse_job)
    await session.commit()


def _analysis(parse_job: ParseJob) -> dict:
    return load_json(parse_job.result_json, {}) or {}


async def get_job_detail(session: AsyncSession, parse_job: ParseJob) -> ParseJobDetailOut:
    settings = get_settings()
    analysis = _analysis(parse_job)

    note_status: str | None = None
    if parse_job.result_note_id:
        note = (await session.execute(select(Note).where(Note.id == parse_job.result_note_id))).scalar_one_or_none()
        note_status = note.status if note else None

    actions = []
    for i, item in enumerate(analysis.get("action_items", [])):
        actions.append(
            ActionItemOut(
                index=i,
                text=item.get("text", ""),
                suggested=item.get("suggested", "todo"),
                converted_todo_id=item.get("converted_todo_id"),
                converted_event_id=item.get("converted_event_id"),
            )
        )

    file_exists = False
    if parse_job.file_path:
        from pathlib import Path

        file_exists = Path(parse_job.file_path).exists()

    return ParseJobDetailOut(
        id=parse_job.id,
        source_type=parse_job.source_type,
        source_url=parse_job.source_url,
        title=parse_job.title,
        status=parse_job.status,
        error_msg=parse_job.error_msg,
        result_note_id=parse_job.result_note_id,
        finished_at=parse_job.finished_at,
        created_at=parse_job.created_at,
        updated_at=parse_job.updated_at,
        duration_sec=int((load_json(parse_job.meta_json, {}) or {}).get("duration_sec") or 0),
        full_text=parse_job.full_text,
        ocr_text=parse_job.ocr_text,
        content_type=(load_json(parse_job.meta_json, {}) or {}).get("content_type", ""),
        summary=analysis.get("summary", ""),
        knowledge_points=analysis.get("knowledge_points", []),
        concepts=analysis.get("concepts", []),
        highlights=analysis.get("highlights", []),
        actions=actions,
        tags=analysis.get("tags", []),
        note_id=parse_job.result_note_id,
        note_status=note_status,
        file_available=file_exists,
    )


def _mark_action(parse_job: ParseJob, index: int, key: str, ref_id: str) -> None:
    analysis = _analysis(parse_job)
    items = analysis.setdefault("action_items", [])
    if 0 <= index < len(items):
        items[index][key] = ref_id
    parse_job.result_json = json.dumps(analysis, ensure_ascii=False)


async def convert_action_to_todo(session: AsyncSession, parse_job: ParseJob, index: int, due_at=None, priority: str = "medium", user_id: str | None = None) -> Todo:
    analysis = _analysis(parse_job)
    item = analysis.get("action_items", [])[index]
    todo = Todo(
        user_id=user_id or parse_job.user_id or DEFAULT_USER_ID,
        title=item.get("text", parse_job.title)[:200] or "来自视频解析的行动点",
        description=f"来自「{parse_job.title}」解析结果",
        priority=TodoPriority(priority) if priority in ("low", "medium", "high") else TodoPriority.MEDIUM,
        due_at=_parse_ts(due_at),
        source="parse",
        source_ref=f"{parse_job.id}:{index}",
    )
    session.add(todo)
    await session.flush()
    _mark_action(parse_job, index, "converted_todo_id", todo.id)
    await session.commit()
    await session.refresh(todo)
    return todo


async def convert_action_to_event(session: AsyncSession, parse_job: ParseJob, index: int, start_at: str, end_at=None, all_day: bool = False, user_id: str | None = None) -> Event:
    analysis = _analysis(parse_job)
    item = analysis.get("action_items", [])[index]
    event = Event(
        user_id=user_id or parse_job.user_id or DEFAULT_USER_ID,
        title=item.get("text", parse_job.title)[:200] or "来自视频解析的安排",
        description=f"来自「{parse_job.title}」解析结果",
        start_at=_parse_ts(start_at),
        end_at=_parse_ts(end_at),
        all_day=all_day,
        source="parse",
        source_ref=f"{parse_job.id}:{index}",
    )
    session.add(event)
    await session.flush()
    _mark_action(parse_job, index, "converted_event_id", event.id)
    await session.commit()
    await session.refresh(event)
    return event
