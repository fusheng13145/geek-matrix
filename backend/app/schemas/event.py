from datetime import datetime

from pydantic import BaseModel, Field


class EventCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = ""
    start_at: datetime
    end_at: datetime | None = None
    all_day: bool = False
    project_id: str | None = None


class EventUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    start_at: datetime | None = None
    end_at: datetime | None = None
    all_day: bool | None = None
    project_id: str | None = None


class EventOut(BaseModel):
    id: str
    title: str
    description: str
    start_at: datetime
    end_at: datetime | None
    all_day: bool
    source: str
    source_ref: str
    project_id: str | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
