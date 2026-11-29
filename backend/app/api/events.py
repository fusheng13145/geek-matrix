"""日程管理 API：月视图范围查询 + CRUD。"""

from datetime import datetime, timedelta

from fastapi import APIRouter, HTTPException, Query, Response
from sqlalchemy import select

from app.api.deps import SessionDep, UserDep
from app.models.base import utcnow
from app.models.event import Event
from app.schemas.common import OkResp
from app.schemas.event import EventCreate, EventOut, EventUpdate

router = APIRouter(prefix="/events", tags=["events"])


def _out(event: Event) -> EventOut:
    return EventOut.model_validate(event)


@router.get("", response_model=list[EventOut])
async def list_events(
    db: SessionDep, ctx: UserDep,
    start: datetime | None = Query(default=None, description="范围起点（ISO）"),
    end: datetime | None = Query(default=None, description="范围终点（ISO）"),
):
    """查询 [start, end) 区间内开始的事件；缺省返回最近 60 天。"""
    stmt = select(Event).where(Event.user_id == ctx.user_id)
    if start:
        stmt = stmt.where(Event.start_at >= start)
    if end:
        stmt = stmt.where(Event.start_at < end)
    stmt = stmt.order_by(Event.start_at).limit(500)
    return [_out(e) for e in (await db.execute(stmt)).scalars().all()]


@router.post("", response_model=EventOut)
async def create_event(db: SessionDep, ctx: UserDep, data: EventCreate):
    event = Event(user_id=ctx.user_id, **data.model_dump())
    db.add(event)
    await db.commit()
    await db.refresh(event)
    return _out(event)


@router.patch("/{event_id}", response_model=EventOut)
async def update_event(db: SessionDep, ctx: UserDep, event_id: str, data: EventUpdate):
    event = (await db.execute(select(Event).where(Event.id == event_id, Event.user_id == ctx.user_id))).scalar_one_or_none()
    if event is None:
        raise HTTPException(404, "日程不存在")
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(event, k, v)
    await db.commit()
    await db.refresh(event)
    return _out(event)


@router.delete("/{event_id}", response_model=OkResp)
async def delete_event(db: SessionDep, ctx: UserDep, event_id: str):
    """软删除：进入回收站。"""
    event = (await db.execute(select(Event).where(Event.id == event_id, Event.user_id == ctx.user_id))).scalar_one_or_none()
    if event is None:
        raise HTTPException(404, "日程不存在")
    event.deleted_at = utcnow()
    await db.commit()
    return OkResp()

@router.get("/export.ics")
async def export_ics(db: SessionDep, ctx: UserDep):
    """导出/订阅日程：iCalendar 格式（可添加到系统日历的订阅 URL）。"""
    events = list(
        (
            await db.execute(
                select(Event).where(Event.user_id == ctx.user_id).order_by(Event.start_at).limit(1000)
            )
        ).scalars()
    )

    def _fmt(dt: datetime) -> str:
        return dt.strftime("%Y%m%dT%H%M%S")

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//GeekMatrix//Personal Workspace//CN",
        "CALSCALE:GREGORIAN",
    ]
    for e in events:
        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:{e.id}@geek-matrix",
                f"SUMMARY:{e.title.replace(chr(10), ' ')}",
                f"DTSTAMP:{_fmt(e.created_at or datetime.now())}",
                f"DTSTART:{_fmt(e.start_at)}",
            ]
        )
        if e.end_at:
            lines.append(f"DTEND:{_fmt(e.end_at)}")
        elif e.all_day:
            lines.append(f"DTEND:{_fmt(e.start_at + timedelta(hours=24))}")
        if e.description:
            lines.append(f"DESCRIPTION:{e.description[:400]}")
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")

    ics_body = "\r\n".join(lines)
    return Response(
        content=ics_body.encode("utf-8"),
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="geek-matrix.ics"'},
    )
