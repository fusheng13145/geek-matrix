"""视频解析 API：上传、任务状态、重试、行动点联动（转待办 / 转日程）。"""

import uuid
from pathlib import Path

from fastapi import APIRouter, HTTPException, UploadFile
from sqlalchemy import select

from app.api.deps import SessionDep
from app.core.config import get_settings
from app.models.todo import Todo
from app.models.event import Event
from app.plugins.sources.local_video import AUDIO_EXTS, VIDEO_EXTS
from app.schemas.common import OkResp
from app.schemas.event import EventOut
from app.schemas.parse import ActionToEventReq, ActionToTodoReq, ParseJobDetailOut, ParseJobOut
from app.schemas.todo import TodoOut
from app.services import parse_service

router = APIRouter(prefix="/parse", tags=["parse"])


@router.post("/upload", response_model=ParseJobOut)
async def upload_video(db: SessionDep, file: UploadFile):
    """上传本地视频/音频，创建解析任务并入队。"""
    settings = get_settings()
    original = Path(file.filename or "video.mp4")
    ext = original.suffix.lower()
    if ext not in VIDEO_EXTS | AUDIO_EXTS:
        raise HTTPException(400, f"不支持的文件格式：{ext}（支持视频 {sorted(VIDEO_EXTS)}，音频 {sorted(AUDIO_EXTS)}）")

    upload_dir = settings.storage_dir / "cache" / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    tmp_path = upload_dir / f"{uuid.uuid4().hex}{ext}"

    max_bytes = settings.max_upload_mb * 1024 * 1024
    size = 0
    try:
        with tmp_path.open("wb") as f:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > max_bytes:
                    raise HTTPException(413, f"文件超过大小限制（{settings.max_upload_mb} MB）")
                f.write(chunk)
    except HTTPException:
        tmp_path.unlink(missing_ok=True)
        raise
    except OSError as exc:
        tmp_path.unlink(missing_ok=True)
        raise HTTPException(500, f"文件保存失败：{exc}") from exc

    if size == 0:
        tmp_path.unlink(missing_ok=True)
        raise HTTPException(400, "上传文件为空")

    parse_job = await parse_service.create_local_video_job(
        db, str(tmp_path), title=original.stem
    )
    return ParseJobOut.model_validate(parse_job)


@router.get("/jobs", response_model=list[ParseJobOut])
async def list_jobs(db: SessionDep, limit: int = 30):
    jobs = await parse_service.list_parse_jobs(db, limit=limit)
    return [ParseJobOut.model_validate(j) for j in jobs]


@router.get("/jobs/{job_id}", response_model=ParseJobDetailOut)
async def get_job(db: SessionDep, job_id: str):
    parse_job = await parse_service.get_parse_job(db, job_id)
    if parse_job is None:
        raise HTTPException(404, "解析任务不存在")
    return await parse_service.get_job_detail(db, parse_job)


@router.post("/jobs/{job_id}/retry", response_model=ParseJobOut)
async def retry_job(db: SessionDep, job_id: str):
    parse_job = await parse_service.get_parse_job(db, job_id)
    if parse_job is None:
        raise HTTPException(404, "解析任务不存在")
    if parse_job.status not in ("FAILED", "COMPLETED"):
        raise HTTPException(400, "任务处理中，无需重试")
    parse_job = await parse_service.retry_parse_job(db, parse_job)
    return ParseJobOut.model_validate(parse_job)


@router.delete("/jobs/{job_id}", response_model=OkResp)
async def delete_job(db: SessionDep, job_id: str):
    parse_job = await parse_service.get_parse_job(db, job_id)
    if parse_job is None:
        raise HTTPException(404, "解析任务不存在")
    await parse_service.delete_parse_job(db, parse_job)
    return OkResp()


@router.post("/jobs/{job_id}/actions/{index}/to-todo", response_model=TodoOut)
async def action_to_todo(db: SessionDep, job_id: str, index: int, data: ActionToTodoReq | None = None):
    parse_job = await parse_service.get_parse_job(db, job_id)
    if parse_job is None:
        raise HTTPException(404, "解析任务不存在")
    analysis = parse_service._analysis(parse_job)
    actions = analysis.get("action_items", [])
    if index < 0 or index >= len(actions):
        raise HTTPException(404, "行动点不存在")
    if actions[index].get("converted_todo_id"):
        todo = (await db.execute(select(Todo).where(Todo.id == actions[index]["converted_todo_id"]))).scalar_one_or_none()
        if todo is not None:
            return TodoOut.model_validate(todo)
    payload = data or ActionToTodoReq()
    todo = await parse_service.convert_action_to_todo(
        db, parse_job, index, due_at=payload.due_at.isoformat() if payload.due_at else None,
        priority=payload.priority,
    )
    return TodoOut.model_validate(todo)


@router.post("/jobs/{job_id}/actions/{index}/to-event", response_model=EventOut)
async def action_to_event(db: SessionDep, job_id: str, index: int, data: ActionToEventReq):
    parse_job = await parse_service.get_parse_job(db, job_id)
    if parse_job is None:
        raise HTTPException(404, "解析任务不存在")
    analysis = parse_service._analysis(parse_job)
    actions = analysis.get("action_items", [])
    if index < 0 or index >= len(actions):
        raise HTTPException(404, "行动点不存在")
    if actions[index].get("converted_event_id"):
        event = (await db.execute(select(Event).where(Event.id == actions[index]["converted_event_id"]))).scalar_one_or_none()
        if event is not None:
            return EventOut.model_validate(event)
    event = await parse_service.convert_action_to_event(
        db, parse_job, index,
        start_at=data.start_at.isoformat(),
        end_at=data.end_at.isoformat() if data.end_at else None,
        all_day=data.all_day,
    )
    return EventOut.model_validate(event)
