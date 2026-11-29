"""API 路由聚合。"""

from fastapi import APIRouter

from app.api import dashboard, events, notes, parse, settings, todos

api_router = APIRouter(prefix="/api")
api_router.include_router(dashboard.router)
api_router.include_router(todos.router)
api_router.include_router(events.router)
api_router.include_router(notes.router)
api_router.include_router(parse.router)
api_router.include_router(settings.router)
