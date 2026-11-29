"""工作台仪表盘：今日待办/日程 + 最近笔记/解析任务聚合。"""

from datetime import datetime, time

from fastapi import APIRouter
from sqlalchemy import select

from app.api.deps import SessionDep, UserDep
from app.models.event import Event
from app.models.todo import Todo
from app.schemas.event import EventOut
from app.schemas.note import NoteSummary
from app.schemas.parse import ParseJobOut
from app.schemas.todo import TodoOut
from app.services import parse_service, note_service

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("")
async def dashboard(db: SessionDep, ctx: UserDep):
    now = datetime.now()
    today_start = datetime.combine(now.date(), time.min)
    today_end = datetime.combine(now.date(), time.max)

    todos = (
        await db.execute(
            select(Todo)
            .where(Todo.user_id == ctx.user_id, Todo.deleted_at.is_(None), Todo.status == "pending",
                   Todo.due_at.isnot(None), Todo.due_at <= today_end)
            .order_by(Todo.due_at)
            .limit(20)
        )
    ).scalars().all()

    events = (
        await db.execute(
            select(Event)
            .where(Event.user_id == ctx.user_id, Event.deleted_at.is_(None), Event.start_at >= today_start, Event.start_at <= today_end)
            .order_by(Event.start_at)
            .limit(20)
        )
    ).scalars().all()

    recent_notes = await note_service.list_notes(db, limit=5, user_id=ctx.user_id)
    recent_jobs = await parse_service.list_parse_jobs(db, limit=5, user_id=ctx.user_id)

    # 今日到期复习项（含自动生成 review 待办）
    from app.services import review as review_service

    reviews_due = await review_service.due_reviews(db, now.date(), user_id=ctx.user_id)

    return {
        "date": now.date().isoformat(),
        "todos_today": [TodoOut.model_validate(t) for t in todos],
        "events_today": [EventOut.model_validate(e) for e in events],
        "recent_notes": [NoteSummary.from_note(n) for n in recent_notes],
        "recent_jobs": [ParseJobOut.model_validate(j) for j in recent_jobs],
        "note_count": await note_service.count_notes(db, user_id=ctx.user_id),
        "reviews_due": reviews_due,
    }
