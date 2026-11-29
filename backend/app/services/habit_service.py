"""习惯打卡服务：CRUD、今日勾选切换、连续天数（streak）与近 14 天记录。"""

import logging
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import DEFAULT_USER_ID
from app.models.habit import Habit, HabitCheck
from app.models.base import utcnow

logger = logging.getLogger(__name__)


async def list_habits(session: AsyncSession, user_id: str) -> list[dict]:
    """习惯列表 + 今日是否打卡 + 连续天数 + 近 14 天勾选集。"""
    habits = list(
        (
            await session.execute(
                select(Habit)
                .where(Habit.user_id == user_id, Habit.deleted_at.is_(None))
                .order_by(Habit.sort_order, Habit.created_at)
            )
        ).scalars()
    )
    today = date.today()
    window_start = today - timedelta(days=13)

    result = []
    for habit in habits:
        checks = list(
            (
                await session.execute(
                    select(HabitCheck.check_date)
                    .where(
                        HabitCheck.habit_id == habit.id,
                        HabitCheck.check_date >= window_start - timedelta(days=365),
                    )
                    .order_by(HabitCheck.check_date)
                )
            ).scalars()
        )
        check_set = {d.isoformat() for d in checks}
        today_checked = today.isoformat() in check_set

        # 连续天数：从今天（或昨天，今天未打卡时从昨天起算）往回数
        streak = 0
        cursor = today if today_checked else today - timedelta(days=1)
        while cursor.isoformat() in check_set:
            streak += 1
            cursor -= timedelta(days=1)

        recent = [d.isoformat() for d in checks if d >= window_start]
        result.append(
            {
                "id": habit.id,
                "name": habit.name,
                "icon": habit.icon,
                "color": habit.color,
                "today_checked": today_checked,
                "streak": streak,
                "recent_dates": recent,
                "total_checks": len(check_set),
            }
        )
    return result


async def create_habit(session: AsyncSession, user_id: str, name: str, icon: str = "✅", color: str = "#4f6ef2") -> Habit:
    count = len(
        list(
            (
                await session.execute(
                    select(Habit).where(Habit.user_id == user_id, Habit.deleted_at.is_(None))
                )
            ).scalars()
        )
    )
    habit = Habit(user_id=user_id, name=name.strip(), icon=icon or "✅", color=color, sort_order=count)
    session.add(habit)
    await session.commit()
    await session.refresh(habit)
    return habit


async def toggle_check(session: AsyncSession, user_id: str, habit_id: str, day: date | None = None) -> dict:
    """切换某天打卡状态（默认今天）；返回 (habit, checked, streak)。"""
    habit = (
        await session.execute(
            select(Habit).where(Habit.id == habit_id, Habit.user_id == user_id, Habit.deleted_at.is_(None))
        )
    ).scalar_one_or_none()
    if habit is None:
        return None, False, 0

    day = day or date.today()
    existing = (
        await session.execute(
            select(HabitCheck).where(HabitCheck.habit_id == habit_id, HabitCheck.check_date == day)
        )
    ).scalar_one_or_none()
    if existing is not None:
        await session.delete(existing)
        checked = False
    else:
        session.add(HabitCheck(user_id=user_id, habit_id=habit_id, check_date=day))
        checked = True
    await session.commit()

    # 重算连续天数
    checks = list(
        (
            await session.execute(
                select(HabitCheck.check_date)
                .where(HabitCheck.habit_id == habit_id)
                .order_by(HabitCheck.check_date)
            )
        ).scalars()
    )
    check_set = {d.isoformat() for d in checks}
    streak = 0
    cursor = day if checked else day - timedelta(days=1)
    while cursor.isoformat() in check_set:
        streak += 1
        cursor -= timedelta(days=1)
    return habit, checked, streak


async def soft_delete_habit(session: AsyncSession, habit: Habit) -> None:
    habit.deleted_at = utcnow()
    await session.commit()
