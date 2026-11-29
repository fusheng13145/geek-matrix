"""认证 API：注册 / 登录 / 当前用户（AUTH_ENABLED=false 时前端无需登录）。"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.deps import SessionDep, UserDep
from app.core.auth import create_token, hash_password, verify_password
from app.core.config import DEFAULT_USER_ID, get_settings
from app.models.user import User

router = APIRouter(prefix="/auth", tags=["auth"])


class RegisterReq(BaseModel):
    username: str = Field(min_length=2, max_length=50)
    password: str = Field(min_length=6, max_length=100)
    display_name: str = Field(default="", max_length=100)


class LoginReq(BaseModel):
    username: str
    password: str


def _serialize(user: User) -> dict:
    return {"id": user.id, "username": user.username, "display_name": user.display_name}


@router.get("/status")
async def auth_status():
    """认证模式：false 时本机单用户免登录。"""
    return {"auth_enabled": get_settings().auth_enabled, "default_user_id": DEFAULT_USER_ID}


@router.post("/register")
async def register(db: SessionDep, data: RegisterReq):
    settings = get_settings()
    if not settings.auth_enabled:
        raise HTTPException(400, "当前为单用户模式（AUTH_ENABLED=false），无需注册")
    existing = (
        await db.execute(select(User).where(User.username == data.username))
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(409, "用户名已存在")
    user = User(
        username=data.username,
        password_hash=hash_password(data.password),
        display_name=data.display_name or data.username,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return {**_serialize(user), "access_token": create_token(user.id, user.username)}


@router.post("/login")
async def login(db: SessionDep, data: LoginReq):
    user = (
        await db.execute(select(User).where(User.username == data.username))
    ).scalar_one_or_none()
    if user is None or not verify_password(data.password, user.password_hash):
        raise HTTPException(401, "用户名或密码错误")
    return {**_serialize(user), "access_token": create_token(user.id, user.username)}


@router.get("/me")
async def me(db: SessionDep, ctx: UserDep):
    user = (await db.execute(select(User).where(User.id == ctx.user_id))).scalar_one_or_none()
    if user is None:
        return {"id": ctx.user_id, "username": "local", "display_name": "本机用户"}
    return _serialize(user)
