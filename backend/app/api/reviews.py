"""复习 API：到期复习项（自动生成待办）与记忆反馈。"""

from datetime import date

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.api.deps import SessionDep, UserDep
from app.services import review as review_service

router = APIRouter(prefix="/reviews", tags=["reviews"])


class AnswerReq(BaseModel):
    result: str = Field(pattern="^(pass|fail)$")


@router.get("/due")
async def due_reviews(db: SessionDep, ctx: UserDep):
    """今日到期复习项（自动生成复习待办，按艾宾浩斯曲线推进）。"""
    return await review_service.due_reviews(db, date.today(), user_id=ctx.user_id)


@router.post("/{item_id}/answer")
async def answer_review(db: SessionDep, item_id: str, data: AnswerReq):
    """记忆反馈：pass 进入下一间隔（1→2→4→7→15 天），fail 重置为 1 天。"""
    item = await review_service.answer_review(db, item_id, data.result)
    if item is None:
        raise HTTPException(404, "复习项不存在或已完成")
    return {
        "id": item.id,
        "interval_stage": item.interval_stage,
        "due_date": item.due_date.isoformat(),
        "status": item.status,
        "last_result": item.last_result,
    }
