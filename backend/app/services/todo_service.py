"""待办服务：内部创建入口（复习联动等自动生成场景复用）。"""

from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import DEFAULT_USER_ID
from app.models.todo import Todo


async def create_todo_internal(
    db: AsyncSession,
    title: str,
    description: str = "",
    due_at: datetime | None = None,
    source: str = "manual",
    source_ref: str = "",
    priority: str = "medium",
    user_id: str = DEFAULT_USER_ID,
) -> Todo:
    """内部创建入口（复习联动等自动生成场景复用）。"""
    todo = Todo(
        user_id=user_id,
        title=title,
        description=description,
        due_at=due_at,
        source=source,
        source_ref=source_ref,
        priority=priority,
    )
    db.add(todo)
    await db.flush()
    return todo
