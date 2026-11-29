"""数据统计 API：近 N 天的笔记/待办完成/解析任务聚合（周报）。"""

from datetime import date, timedelta

from fastapi import APIRouter, Query
from sqlalchemy import select

from app.api.deps import SessionDep, UserDep
from app.models.base import utcnow
from app.models.event import Event
from app.models.job import ParseJob
from app.models.note import Note
from app.models.todo import Todo

router = APIRouter(prefix="/stats", tags=["stats"])


@router.get("/weekly")
async def weekly_stats(db: SessionDep, ctx: UserDep, days: int = Query(default=7, ge=1, le=366)):
    """按天聚合最近 N 天：新建笔记 / 完成待办 / 解析任务数 + 汇总。"""
    today = utcnow().date()
    start = today - timedelta(days=days - 1)
    start_dt = datetime_min(start)

    notes = list(
        (
            await db.execute(
                select(Note).where(
                    Note.user_id == ctx.user_id,
                    Note.deleted_at.is_(None),
                    Note.created_at >= start_dt,
                )
            )
        ).scalars()
    )
    todos_done = list(
        (
            await db.execute(
                select(Todo).where(
                    Todo.user_id == ctx.user_id,
                    Todo.completed_at >= start_dt,
                )
            )
        ).scalars()
    )
    jobs = list(
        (
            await db.execute(
                select(ParseJob).where(
                    ParseJob.user_id == ctx.user_id,
                    ParseJob.created_at >= start_dt,
                )
            )
        ).scalars()
    )
    events = list(
        (
            await db.execute(
                select(Event).where(
                    Event.user_id == ctx.user_id,
                    Event.deleted_at.is_(None),
                    Event.start_at >= start_dt,
                )
            )
        ).scalars()
    )

    def _key(d: date) -> str:
        return d.isoformat()

    per_day: dict[str, dict] = {
        _key(start + timedelta(days=i)): {"date": _key(start + timedelta(days=i)), "notes": 0, "todos_done": 0, "jobs": 0, "events": 0}
        for i in range(days)
    }
    for n in notes:
        per_day.setdefault(_key(n.created_at.date()), {"date": _key(n.created_at.date()), "notes": 0, "todos_done": 0, "jobs": 0, "events": 0})["notes"] += 1
    for t in todos_done:
        if t.completed_at:
            per_day.setdefault(_key(t.completed_at.date()), {"date": _key(t.completed_at.date()), "notes": 0, "todos_done": 0, "jobs": 0, "events": 0})["todos_done"] += 1
    for j in jobs:
        per_day.setdefault(_key(j.created_at.date()), {"date": _key(j.created_at.date()), "notes": 0, "todos_done": 0, "jobs": 0, "events": 0})["jobs"] += 1
    for e in events:
        per_day.setdefault(_key(e.start_at.date()), {"date": _key(e.start_at.date()), "notes": 0, "todos_done": 0, "jobs": 0, "events": 0})["events"] += 1

    return {
        "days": [per_day[_key(start + timedelta(days=i))] for i in range(days)],
        "totals": {
            "notes": len(notes),
            "todos_done": len(todos_done),
            "jobs": len(jobs),
            "events": len(events),
        },
    }


def datetime_min(d: date):
    """date → 当天 00:00 的 naive datetime。"""
    from datetime import datetime as _dt

    return _dt(d.year, d.month, d.day)
