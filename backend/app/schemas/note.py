from datetime import datetime

from pydantic import BaseModel, Field

from app.models.note import KnowledgePoint


class NoteCreate(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    content: str = ""
    tags: list[str] = []
    project_id: str | None = None


class NoteUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    content: str | None = None
    tags: list[str] | None = None
    project_id: str | None = None


class NoteOut(BaseModel):
    id: str
    title: str
    content: str
    status: str
    source_type: str
    source_url: str
    author: str
    duration_sec: int
    tags: list[str] = []
    project_id: str | None = None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_note(cls, note) -> "NoteOut":  # noqa: ANN001
        return cls(
            id=note.id,
            title=note.title,
            content=note.content,
            status=note.status,
            source_type=note.source_type,
            source_url=note.source_url,
            author=note.author,
            duration_sec=note.duration_sec,
            tags=[t.name for t in note.tags],
            project_id=note.project_id,
            created_at=note.created_at,
            updated_at=note.updated_at,
        )


class NoteSummary(BaseModel):
    id: str
    title: str
    status: str
    source_type: str
    source_url: str
    tags: list[str] = []
    project_id: str | None = None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_note(cls, note) -> "NoteSummary":  # noqa: ANN001
        return cls(
            id=note.id,
            title=note.title,
            status=note.status,
            source_type=note.source_type,
            source_url=note.source_url,
            tags=[t.name for t in note.tags],
            project_id=note.project_id,
            created_at=note.created_at,
            updated_at=note.updated_at,
        )


class KnowledgePointOut(BaseModel):
    id: str
    title: str
    content: str
    level: int
    start_time: int | None
    end_time: int | None
    sort_order: int

    model_config = {"from_attributes": True}


class NoteDetailOut(NoteOut):
    knowledge_points: list[KnowledgePointOut] = []

    @classmethod
    def from_note(cls, note) -> "NoteDetailOut":  # noqa: ANN001
        base = NoteOut.from_note(note)
        return cls(
            **base.model_dump(),
            knowledge_points=[KnowledgePointOut.model_validate(kp) for kp in note.knowledge_points],
        )


class SearchHit(BaseModel):
    note: NoteSummary
    # 命中的片段（来自 FTS 高亮截取）
    snippet: str = ""
