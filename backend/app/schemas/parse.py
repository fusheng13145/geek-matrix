from datetime import datetime

from pydantic import BaseModel, Field


class ImportUrlReq(BaseModel):
    """链接导入请求：抖音分享口令 / 短链 / 完整链接均可。"""

    url: str = Field(min_length=4, max_length=2000)


class ParseJobOut(BaseModel):
    id: str
    source_type: str
    source_url: str
    title: str
    status: str
    error_msg: str
    result_note_id: str | None
    finished_at: datetime | None
    created_at: datetime
    updated_at: datetime
    # 去重命中标记：true 表示返回的是已有任务/已有结果
    duplicate: bool = False

    model_config = {"from_attributes": True}


class ActionItemOut(BaseModel):
    index: int
    text: str
    suggested: str = "todo"  # todo / event
    converted_todo_id: str | None = None
    converted_event_id: str | None = None


class ParseJobDetailOut(ParseJobOut):
    duration_sec: int = 0
    full_text: str = ""
    ocr_text: str = ""
    summary: str = ""
    knowledge_points: list[dict] = []
    concepts: list[dict] = []
    highlights: list[dict] = []
    actions: list[ActionItemOut] = []
    tags: list[str] = []
    # 笔记草稿（若已生成）
    note_id: str | None = None
    note_status: str | None = None
    file_available: bool = False


class ActionToTodoReq(BaseModel):
    """行动点转待办，可补充截止时间。"""

    due_at: datetime | None = None
    priority: str = "medium"


class ActionToEventReq(BaseModel):
    """行动点转日程事件，由用户选择起止时间。"""

    start_at: datetime
    end_at: datetime | None = None
    all_day: bool = False
