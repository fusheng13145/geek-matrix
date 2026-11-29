"""异步任务：通用队列 Job + 视频解析任务 ParseJob。"""

from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Enum, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import (
    Base,
    JobStatus,
    ParseStatus,
    PkMixin,
    TimestampMixin,
    UserMixin,
    new_uuid,
    utcnow,
)


class Job(Base, PkMixin, TimestampMixin):
    """通用任务队列：worker 轮询认领；断点续传由各任务自身产物保障。"""

    __tablename__ = "jobs"

    type: Mapped[str] = mapped_column(String(50), index=True)  # parse_video / cleanup_storage / ...
    payload_json: Mapped[str] = mapped_column(Text, default="{}")
    status: Mapped[str] = mapped_column(Enum(JobStatus, values_callable=lambda e: [i.value for i in e]), default=JobStatus.PENDING, index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=2)
    run_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_error: Mapped[str] = mapped_column(Text, default="")


class ParseJob(Base, PkMixin, TimestampMixin, UserMixin):
    """视频解析任务：六状态流转，中间产物落盘支撑断点续传。"""

    __tablename__ = "parse_jobs"

    source_type: Mapped[str] = mapped_column(String(30))  # local_video / douyin / ...
    source_url: Mapped[str] = mapped_column(String(500), default="")
    title: Mapped[str] = mapped_column(String(300), default="")
    status: Mapped[str] = mapped_column(
        Enum(ParseStatus, values_callable=lambda e: [i.value for i in e]),
        default=ParseStatus.PENDING,
        index=True,
    )
    # 原始文件（视频/音频）本地路径
    file_path: Mapped[str] = mapped_column(String(500), default="")
    # 内容哈希（SHA256），导入去重用
    content_hash: Mapped[str] = mapped_column(String(64), default="", index=True)
    # 元数据（时长/作者等），JSON 字符串
    meta_json: Mapped[str] = mapped_column(Text, default="{}")
    # OCR 画面文字（带时间戳标记）
    ocr_text: Mapped[str] = mapped_column(Text, default="")
    # 转写全文本（带时间戳标记）
    full_text: Mapped[str] = mapped_column(Text, default="")
    # AI 解析结构化结果（摘要/知识点/行动点等），JSON 字符串
    result_json: Mapped[str] = mapped_column(Text, default="")
    result_note_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    error_msg: Mapped[str] = mapped_column(Text, default="")

    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


def parse_payload(data: dict[str, Any]) -> str:
    import json

    return json.dumps(data, ensure_ascii=False)


def load_json(raw: str, default: Any = None) -> Any:
    import json

    if not raw:
        return default
    try:
        return json.loads(raw)
    except (ValueError, TypeError):
        return default


__all__ = ["Job", "JobStatus", "ParseJob", "ParseStatus", "load_json", "new_uuid", "parse_payload"]
