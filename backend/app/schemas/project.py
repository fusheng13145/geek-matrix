"""项目 Schema。"""

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = ""
    status: str = Field(default="active", pattern="^(active|completed|archived)$")
    tech_stack: list[str] = []
    repo_url: str = ""
    local_path: str = ""
    start_date: date | None = None


class ProjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    status: str | None = Field(default=None, pattern="^(active|completed|archived)$")
    tech_stack: list[str] | None = None
    repo_url: str | None = None
    local_path: str | None = None
    start_date: date | None = None


class ProjectOut(BaseModel):
    id: str
    name: str
    description: str
    status: str
    tech_stack: list[str] = []
    repo_url: str
    local_path: str
    start_date: date | None
    # 任务进度（列表接口聚合）
    todos_total: int = 0
    todos_done: int = 0
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ProjectDetailOut(ProjectOut):
    todos: list[dict] = []
    events: list[dict] = []
    notes: list[dict] = []
    events_count: int = 0
    notes_count: int = 0
