"""API 路由聚合。"""

from fastapi import APIRouter

from app.api import (
    auth,
    backup,
    dashboard,
    events,
    graph,
    habits,
    notes,
    parse,
    projects,
    reviews,
    search,
    settings,
    stats,
    sync,
    todos,
    trash,
)

api_router = APIRouter(prefix="/api")
api_router.include_router(auth.router)
api_router.include_router(backup.router)
api_router.include_router(dashboard.router)
api_router.include_router(todos.router)
api_router.include_router(events.router)
api_router.include_router(notes.router)
api_router.include_router(parse.router)
api_router.include_router(projects.router)
api_router.include_router(search.router)
api_router.include_router(reviews.router)
api_router.include_router(graph.router)
api_router.include_router(habits.router)
api_router.include_router(sync.router)
api_router.include_router(stats.router)
api_router.include_router(trash.router)
api_router.include_router(settings.router)
