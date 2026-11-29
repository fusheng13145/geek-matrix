"""API 依赖注入。"""

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Header, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import decode_token
from app.core.config import DEFAULT_USER_ID, get_settings
from app.core.db import get_db


@dataclass
class UserCtx:
    """当前用户上下文：AUTH_ENABLED=false 时固定默认用户。"""

    user_id: str
    username: str = "local"


def get_user_ctx(authorization: Annotated[str | None, Header()] = None) -> UserCtx:
    if not get_settings().auth_enabled:
        return UserCtx(user_id=DEFAULT_USER_ID)
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="未登录或缺少令牌")
    payload = decode_token(authorization.split(" ", 1)[1].strip())
    if payload is None:
        raise HTTPException(status_code=401, detail="登录已过期，请重新登录")
    return UserCtx(user_id=payload["sub"], username=payload.get("username", ""))


def user_ctx_from_header(authorization: str | None) -> UserCtx:
    """供非 Header 注入场景（测试/内部调用）复用。"""
    return get_user_ctx(authorization)


SessionDep = Annotated[AsyncSession, Depends(get_db)]
UserDep = Annotated[UserCtx, Depends(get_user_ctx)]
