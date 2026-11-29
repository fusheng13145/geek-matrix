"""笔记生成：解析结果 → 标准 Markdown 笔记草稿 + 知识点记录（沿用初版方案输出规范）。"""

import logging
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import DEFAULT_USER_ID
from app.models.base import new_uuid
from app.models.job import ParseJob
from app.models.note import KnowledgePoint, Note
from app.plugins.ai.knowledge_extract import format_ts
from app.plugins.framework.registry import registry
from app.services import fts

logger = logging.getLogger(__name__)

SOURCE_LABELS = {
    "local_video": "本地文件",
    "douyin": "抖音",
    "bilibili": "B站",
    "webclip": "网页剪藏",
    "rss": "RSS 文章",
}


def _fmt_duration(sec: int) -> str:
    return f"{sec // 60:02d}:{sec % 60:02d}"


def _ts_bracket(start: Any, end: Any) -> str:
    """时间戳片段；纯文本知识点（无时间）返回空串。"""
    if start is None and end is None:
        return ""
    return f" [{format_ts(start)} - {format_ts(end)}]"


def build_markdown(meta: dict, analysis: dict) -> str:
    title = meta.get("title") or "未命名视频"
    source_label = SOURCE_LABELS.get(meta.get("source_type", ""), meta.get("source_type", "未知来源"))
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    # 来源行：按内容类型组装（文档无时长/作者）
    source_parts = [f"来源：{source_label}"]
    if meta.get("author"):
        source_parts.append(f"作者：{meta['author']}")
    if int(meta.get("duration_sec") or 0) > 0:
        source_parts.append(f"时长：{_fmt_duration(int(meta['duration_sec']))}")

    lines: list[str] = [
        f"# {title}",
        f"> {' | '.join(source_parts)}",
        f"> 解析时间：{now}",
        "",
        "## 核心摘要",
        analysis.get("summary", "（无摘要）"),
        "",
    ]

    kps = analysis.get("knowledge_points", [])
    lines.append("## 知识点梳理")
    if kps:
        for i, kp in enumerate(kps, 1):
            lines.append(f"### {i}. {kp.get('title', '')}{_ts_bracket(kp.get('start'), kp.get('end'))}")
            if kp.get("content"):
                lines.append(kp["content"])
            for child in kp.get("children", []):
                cts = _ts_bracket(child.get("start"), child.get("end"))
                lines.append(f"- **{child.get('title', '')}**{cts}：{child.get('content', '')}")
            lines.append("")
    else:
        lines.append("（未提取到知识点）")
        lines.append("")

    concepts = analysis.get("concepts", [])
    lines.append("## 关键概念")
    if concepts:
        lines.extend(f"- **{c.get('term', '')}**：{c.get('definition', '')}" for c in concepts)
    else:
        lines.append("（无）")
    lines.append("")

    highlights = analysis.get("highlights", [])
    lines.append("## 金句与干货")
    if highlights:
        lines.extend(
            f"{i}. {h.get('text', '')} [{format_ts(h.get('start'))}]"
            for i, h in enumerate(highlights, 1)
        )
    else:
        lines.append("（无）")
    lines.append("")

    actions = analysis.get("action_items", [])
    lines.append("## 行动与思考")
    if actions:
        lines.extend(f"- [ ] {a.get('text', '')}" for a in actions)
    else:
        lines.append("- （无行动点）")
    lines.append("")

    tags = analysis.get("tags", [])
    lines.append("## 标签")
    lines.append(" ".join(f"#{t}" for t in tags) if tags else "（无）")
    lines.append("")

    if analysis.get("degraded"):
        lines.append("---")
        lines.append("> ⚠️ 本笔记在降级模式下生成：AI 解析未完成，仅保留转写原文，可在「行动与思考」后查看。")
        lines.append("")

    return "\n".join(lines)


def _flatten_points(analysis: dict) -> list[dict]:
    """知识点展开为有序记录（一级 + 二级）。"""
    rows: list[dict] = []
    for i, kp in enumerate(analysis.get("knowledge_points", [])):
        rows.append(
            {
                "title": kp.get("title", ""),
                "content": kp.get("content", ""),
                "level": 1,
                "start_time": kp.get("start"),
                "end_time": kp.get("end"),
                "sort_order": i * 10,
            }
        )
        for j, child in enumerate(kp.get("children", [])):
            rows.append(
                {
                    "title": child.get("title", ""),
                    "content": child.get("content", ""),
                    "level": 2,
                    "start_time": child.get("start"),
                    "end_time": child.get("end"),
                    "sort_order": i * 10 + j + 1,
                }
            )
    return rows


async def save_note(session: AsyncSession, parse_job: ParseJob, meta: dict, analysis: dict, degraded: bool = False) -> Note:
    """生成笔记草稿并入库；同任务重复生成时覆盖原草稿。"""
    content = build_markdown(meta, analysis)
    tags = [str(t) for t in analysis.get("tags", [])]

    note = Note(
        id=new_uuid(),
        user_id=parse_job.user_id,
        title=meta.get("title") or "未命名视频",
        content=content,
        status="draft",
        source_type=meta.get("source_type", "local_video"),
        source_url=meta.get("source_url", ""),
        author=meta.get("author", ""),
        duration_sec=int(meta.get("duration_sec") or 0),
    )
    session.add(note)
    await session.flush()

    if tags:
        from app.services.note_service import ensure_tags

        tag_objs = await ensure_tags(session, tags)
        from app.models.note import NoteTag

        for tag in tag_objs:
            session.add(NoteTag(note_id=note.id, tag_id=tag.id))

    for row in _flatten_points(analysis):
        session.add(
            KnowledgePoint(
                user_id=parse_job.user_id,
                note_id=note.id,
                title=row["title"],
                content=row["content"],
                level=row["level"],
                start_time=row["start_time"],
                end_time=row["end_time"],
                sort_order=row["sort_order"],
            )
        )

    if degraded:
        note.content += "\n\n---\n\n## 转写原文\n\n" + (parse_job.full_text or "")

    await session.flush()
    await fts.index_note(session, note.id, note.title, tags, note.content)
    await session.flush()
    return note
