"""日程管理 API：月视图范围查询 + CRUD。"""

from datetime import datetime

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select

from app.api.deps import SessionDep
from app.core.config import DEFAULT_USER_ID
from app.models.event import Event
from app.schemas.common import OkResp
from app.schemas.event import EventCreate, EventOut, EventUpdate

router = APIRouter(prefix="/events", tags=["events"])


def _out(event: Event) -> EventOut:
    return EventOut.model_validate(event)


@router.get("", response_model=list[EventOut])
async def list_events(
    db: SessionDep,
    start: datetime | None = Query(default=None, description="范围起点（ISO）"),
    end: datetime | None = Query(default=None, description="范围终点（ISO）"),
):
    """查询 [start, end) 区间内开始的事件；缺省返回最近 60 天。"""
    stmt = select(Event).where(Event.user_id == DEFAULT_USER_ID)
    if start:
        stmt = stmt.where(Event.start_at >= start)
    if end:
        stmt = stmt.where(Event.start_at < end)
    stmt = stmt.order_by(Event.start_at).limit(500)
    return [_out(e) for e in (await db.execute(stmt)).scalars().all()]


@router.post("", response_model=EventOut)
async def create_event(db: SessionDep, data: EventCreate):
    event = Event(user_id=DEFAULT_USER_ID, **data.model_dump())
    db.add(event)
    await db.commit()
    await db.refresh(event)
    return _out(event)


@router.patch("/{event_id}", response_model=EventOut)
async def update_event(db: SessionDep, event_id: str, data: EventUpdate):
    event = (await db.execute(select(Event).where(Event.id == event_id))).scalar_one_or_none()
    if event is None:
        raise HTTPException(404, "日程不存在")
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(event, k, v)
    await db.commit()
    await db.refresh(event)
    return _out(event)


@router.delete("/{event_id}", response_model=OkResp)
async def delete_event(db: SessionDep, event_id: str):
    event = (await db.execute(select(Event).where(Event.id == event_id))).scalar_one_or_none()
    if event is None:
        raise HTTPException(404, "日程不存在")
    await db.delete(event)
    await db.commit()
    return OkResp()
