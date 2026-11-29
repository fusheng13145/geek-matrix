from datetime import datetime

from pydantic import BaseModel, Field

from app.models.todo import TodoPriority


class TodoCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = ""
    priority: TodoPriority = TodoPriority.MEDIUM
    due_at: datetime | None = None
    project_id: str | None = None
    repeat: str = Field(default="none", pattern="^(none|daily|weekly)$")


class TodoUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    priority: TodoPriority | None = None
    due_at: datetime | None = None
    status: str | None = Field(default=None, pattern="^(pending|in_progress|done)$")
    project_id: str | None = None
    repeat: str | None = None


class TodoOut(BaseModel):
    id: str
    title: str
    description: str
    priority: str
    status: str
    due_at: datetime | None
    source: str
    source_ref: str
    project_id: str | None = None
    repeat: str
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
