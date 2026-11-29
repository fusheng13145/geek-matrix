"""待办清单 API。"""

from datetime import datetime, time

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from app.api.deps import SessionDep, UserDep
from app.models.base import utcnow
from app.models.todo import Todo
from app.schemas.common import OkResp
from app.schemas.todo import TodoCreate, TodoOut, TodoUpdate

router = APIRouter(prefix="/todos", tags=["todos"])


def _out(todo: Todo) -> TodoOut:
    return TodoOut.model_validate(todo)


@router.get("", response_model=list[TodoOut])
async def list_todos(
    db: SessionDep, ctx: UserDep,
    status: str | None = None,
    priority: str | None = None,
    limit: int = 100,
    offset: int = 0,
):
    stmt = select(Todo).where(Todo.user_id == ctx.user_id, Todo.deleted_at.is_(None))
    if status:
        stmt = stmt.where(Todo.status == status)
    if priority:
        stmt = stmt.where(Todo.priority == priority)
    stmt = stmt.order_by(Todo.status, Todo.due_at.isnot(None), Todo.due_at, Todo.created_at.desc())
    stmt = stmt.limit(limit).offset(offset)
    return [_out(t) for t in (await db.execute(stmt)).scalars().all()]


@router.get("/today", response_model=list[TodoOut])
async def today_todos(db: SessionDep, ctx: UserDep):
    """今日待办：未完成 且（今天到期 或 已逾期）。"""
    now = datetime.now()
    today_end = datetime.combine(now.date(), time.max)
    stmt = (
        select(Todo)
        .where(
            Todo.user_id == ctx.user_id,
            Todo.deleted_at.is_(None),
            Todo.status == "pending",
            Todo.due_at.isnot(None),
            Todo.due_at <= today_end,
        )
        .order_by(Todo.due_at)
    )
    return [_out(t) for t in (await db.execute(stmt)).scalars().all()]


@router.post("", response_model=TodoOut)
async def create_todo(db: SessionDep, ctx: UserDep, data: TodoCreate):
    todo = Todo(user_id=ctx.user_id, **data.model_dump())
    db.add(todo)
    await db.commit()
    await db.refresh(todo)
    return _out(todo)


@router.patch("/{todo_id}", response_model=TodoOut)
async def update_todo(db: SessionDep, ctx: UserDep, todo_id: str, data: TodoUpdate):
    todo = (await db.execute(select(Todo).where(Todo.id == todo_id, Todo.user_id == ctx.user_id))).scalar_one_or_none()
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
async def delete_todo(db: SessionDep, ctx: UserDep, todo_id: str):
    """软删除：进入回收站。"""
    todo = (await db.execute(select(Todo).where(Todo.id == todo_id, Todo.user_id == ctx.user_id))).scalar_one_or_none()
    if todo is None:
        raise HTTPException(404, "待办不存在")
    todo.deleted_at = utcnow()
    await db.commit()
    return OkResp()
