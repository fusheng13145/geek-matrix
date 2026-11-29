"""待办清单 API。"""

from datetime import datetime, time

from fastapi import APIRouter, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import SessionDep
from app.core.config import DEFAULT_USER_ID
from app.models.todo import Todo, TodoPriority
from app.schemas.common import OkResp
from app.schemas.todo import TodoCreate, TodoOut, TodoUpdate

router = APIRouter(prefix="/todos", tags=["todos"])


def _out(todo: Todo) -> TodoOut:
    return TodoOut.model_validate(todo)


@router.get("", response_model=list[TodoOut])
async def list_todos(
    db: SessionDep,
    status: str | None = None,
    priority: str | None = None,
    limit: int = 100,
    offset: int = 0,
):
    stmt = select(Todo).where(Todo.user_id == DEFAULT_USER_ID)
    if status:
        stmt = stmt.where(Todo.status == status)
    if priority:
        stmt = stmt.where(Todo.priority == priority)
    stmt = stmt.order_by(Todo.status, Todo.due_at.isnot(None), Todo.due_at, Todo.created_at.desc())
    stmt = stmt.limit(limit).offset(offset)
    return [_out(t) for t in (await db.execute(stmt)).scalars().all()]


@router.get("/today", response_model=list[TodoOut])
async def today_todos(db: SessionDep):
    """今日待办：未完成 且（今天到期 或 已逾期）。"""
    now = datetime.now()
    today_end = datetime.combine(now.date(), time.max)
    stmt = (
        select(Todo)
        .where(
            Todo.user_id == DEFAULT_USER_ID,
            Todo.status == "pending",
            Todo.due_at.isnot(None),
            Todo.due_at <= today_end,
        )
        .order_by(Todo.due_at)
    )
    return [_out(t) for t in (await db.execute(stmt)).scalars().all()]


@router.post("", response_model=TodoOut)
async def create_todo(db: SessionDep, data: TodoCreate):
    todo = Todo(user_id=DEFAULT_USER_ID, **data.model_dump())
    db.add(todo)
    await db.commit()
    await db.refresh(todo)
    return _out(todo)


@router.patch("/{todo_id}", response_model=TodoOut)
async def update_todo(db: SessionDep, todo_id: str, data: TodoUpdate):
    todo = (await db.execute(select(Todo).where(Todo.id == todo_id))).scalar_one_or_none()
    if todo is None:
        raise HTTPException(404, "待办不存在")
    payload = data.model_dump(exclude_unset=True)
    if "status" in payload:
        todo.completed_at = datetime.now() if payload["status"] == "done" else None
    for k, v in payload.items():
        setattr(todo, k, v)
    await db.commit()
    await db.refresh(todo)
    return _out(todo)


@router.delete("/{todo_id}", response_model=OkResp)
async def delete_todo(db: SessionDep, todo_id: str):
    todo = (await db.execute(select(Todo).where(Todo.id == todo_id))).scalar_one_or_none()
    if todo is None:
        raise HTTPException(404, "待办不存在")
    await db.delete(todo)
    await db.commit()
    return OkResp()


async def create_todo_internal(
    db: AsyncSession,
    title: str,
    description: str = "",
    due_at: datetime | None = None,
    source: str = "manual",
    source_ref: str = "",
) -> Todo:
    """内部创建入口（阶段四复习联动自动生成待办时复用）。"""
    todo = Todo(
        user_id=DEFAULT_USER_ID,
        title=title,
        description=description,
        due_at=due_at,
        source=source,
        source_ref=source_ref,
    )
    db.add(todo)
    await db.flush()
    return todo
