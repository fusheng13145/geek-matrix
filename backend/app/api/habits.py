"""习惯打卡 API。"""

from datetime import date

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.api.deps import SessionDep, UserDep
from app.models.habit import Habit
from app.services import habit_service

router = APIRouter(prefix="/habits", tags=["habits"])


class HabitCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    icon: str = Field(default="✅", max_length=20)
    color: str = Field(default="#4f6ef2", max_length=20)


class CheckReq(BaseModel):
    date: str | None = Field(default=None, description="YYYY-MM-DD，默认今天")


@router.get("")
async def list_habits(db: SessionDep, ctx: UserDep):
    return await habit_service.list_habits(db, ctx.user_id)


@router.post("")
async def create_habit(db: SessionDep, ctx: UserDep, data: HabitCreate):
    habit = await habit_service.create_habit(db, ctx.user_id, data.name, data.icon, data.color)
    return {"id": habit.id, "name": habit.name}


@router.post("/{habit_id}/toggle")
async def toggle_check(db: SessionDep, ctx: UserDep, habit_id: str, data: CheckReq | None = None):
    day = date.fromisoformat(data.date) if data and data.date else date.today()
    habit, checked, streak = await habit_service.toggle_check(db, ctx.user_id, habit_id, day)
    if habit is None:
        raise HTTPException(404, "习惯不存在")
    return {"id": habit.id, "checked": checked, "streak": streak}


@router.delete("/{habit_id}")
async def delete_habit(db: SessionDep, ctx: UserDep, habit_id: str):
    habit = (
        await db.execute(
            __import__("sqlalchemy").select(Habit).where(
                Habit.id == habit_id, Habit.user_id == ctx.user_id, Habit.deleted_at.is_(None)
            )
        )
    ).scalar_one_or_none()
    if habit is None:
        raise HTTPException(404, "习惯不存在")
    await habit_service.soft_delete_habit(db, habit)
    return {"ok": True}
