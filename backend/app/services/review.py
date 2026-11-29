"""艾宾浩斯复习联动：间隔 1/2/4/7/15 天，答错重置为 1 天。

- 笔记「确认入库」时为一级知识点自动创建复习项（首个复习为次日）
- 复习到期时自动生成 review 待办（幂等，按 source_ref 去重）
- 答对进入下一间隔；完成全部间隔标记 done；答错重置回 1 天
"""

import logging
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import DEFAULT_USER_ID
from app.models.base import utcnow
from app.models.note import KnowledgePoint, Note
from app.models.smart import ReviewItem
from app.models.todo import Todo
from app.services.todo_service import create_todo_internal

logger = logging.getLogger(__name__)

# 艾宾浩斯间隔序列（天）：1 / 2 / 4 / 7 / 15
EBBINGHAUS_INTERVALS = [1, 2, 4, 7, 15]


def next_due(stage: int, from_date: date | None = None) -> date:
    """第 stage 阶段完成后，下一次复习日期。"""
    base = from_date or date.today()
    interval = EBBINGHAUS_INTERVALS[min(stage, len(EBBINGHAUS_INTERVALS) - 1)]
    return base + timedelta(days=interval)


async def ensure_for_note(session: AsyncSession, note) -> int:  # noqa: ANN001
    """为已发布笔记的一级知识点创建复习项（幂等）。返回新建数量。"""
    kps = [kp for kp in note.knowledge_points if kp.level == 1 and (kp.title or kp.content)]
    if not kps:
        return 0
    existing = {
        r.knowledge_point_id
        for r in (
            await session.execute(
                select(ReviewItem).where(ReviewItem.note_id == note.id)
            )
        ).scalars()
    }
    created = 0
    for kp in kps:
        if kp.id in existing:
            continue
        session.add(
            ReviewItem(
                user_id=DEFAULT_USER_ID,
                knowledge_point_id=kp.id,
                note_id=note.id,
                interval_stage=0,
                due_date=next_due(0),
                status="active",
            )
        )
        created += 1
    if created:
        await session.commit()
        logger.info("笔记 %s 新增 %d 个复习项", note.id[:8], created)
    else:
        await session.commit()
    return created


async def due_reviews(session: AsyncSession, today: date | None = None, user_id: str | None = None) -> list[dict]:
    """到期复习项（含笔记/知识点标题），并自动生成复习待办（幂等）。"""
    today = today or date.today()
    stmt = (
        select(ReviewItem, KnowledgePoint, Note)
        .join(KnowledgePoint, KnowledgePoint.id == ReviewItem.knowledge_point_id)
        .join(Note, Note.id == ReviewItem.note_id)
        .where(ReviewItem.status == "active", ReviewItem.due_date <= today)
        .order_by(ReviewItem.due_date)
        .limit(50)
    )
    if user_id:
        stmt = stmt.where(ReviewItem.user_id == user_id)
    rows = (await session.execute(stmt)).all()

    items: list[dict] = []
    for item, kp, note in rows:
        # 自动生成复习待办（幂等：同一复习项同一阶段只生成一次）
        source_ref = f"review:{item.id}:{item.interval_stage}"
        todo = (
            await session.execute(
                select(Todo).where(Todo.source == "review", Todo.source_ref == source_ref)
            )
        ).scalar_one_or_none()
        if todo is None:
            todo = await create_todo_internal(
                session,
                user_id=item.user_id or DEFAULT_USER_ID,
                title=f"复习：{kp.title or note.title}",
                description=f"来自笔记「{note.title}」（第 {item.interval_stage + 1} 轮，"
                f"间隔 {EBBINGHAUS_INTERVALS[min(item.interval_stage, len(EBBINGHAUS_INTERVALS) - 1)]} 天）",
                due_at=None,
                source="review",
                source_ref=source_ref,
            )
        items.append(
            {
                "id": item.id,
                "note_id": note.id,
                "note_title": note.title,
                "knowledge_point": kp.title or kp.content[:40],
                "interval_stage": item.interval_stage,
                "due_date": item.due_date.isoformat(),
                "todo_id": todo.id,
            }
        )
    await session.commit()
    return items


async def answer_review(session: AsyncSession, item_id: str, result: str) -> ReviewItem | None:
    """处理复习反馈：pass 进入下一间隔 / fail 重置为 1 天；联动待办标记完成。"""
    item = (
        await session.execute(select(ReviewItem).where(ReviewItem.id == item_id))
    ).scalar_one_or_none()
    if item is None or item.status != "active":
        return None

    today = date.today()
    item.last_result = result
    if result == "pass":
        item.interval_stage += 1
        if item.interval_stage >= len(EBBINGHAUS_INTERVALS):
            item.status = "done"
        else:
            item.due_date = next_due(item.interval_stage, today)
    else:  # fail：重置回第一阶段
        item.interval_stage = 0
        item.due_date = next_due(0, today)

    # 完成本轮生成的复习待办
    todos = (
        await session.execute(
            select(Todo).where(Todo.source == "review", Todo.source_ref.like(f"review:{item.id}:%"),
                               Todo.status == "pending")
        )
    ).scalars().all()
    for todo in todos:
        todo.status = "done"
        todo.completed_at = utcnow()

    await session.commit()
    await session.refresh(item)
    return item
