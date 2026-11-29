"""知识点提取 AI 插件：转写文本 / 文档正文 → 结构化知识。

- 结构化输出经 Pydantic 校验，解析失败自动重试一次
- 超长视频按 max_segment_sec 时间窗分段解析；长文档按段落切块，最后整体合并
"""

import logging
import re
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from app.plugins.ai.llm import LLMClient, LLMError
from app.plugins.framework.base import BaseAIPlugin
from app.plugins.framework.registry import registry

logger = logging.getLogger(__name__)


# ---- 结构化输出规范 ----
class KPChild(BaseModel):
    title: str
    content: str = ""
    start: int | None = None
    end: int | None = None


class KnowledgePoint(BaseModel):
    title: str
    content: str = ""
    start: int | None = None
    end: int | None = None
    children: list[KPChild] = []


class Concept(BaseModel):
    term: str
    definition: str = ""


class Highlight(BaseModel):
    text: str
    start: int | None = None


class ActionItem(BaseModel):
    text: str
    suggested: str = "todo"  # todo / event


class Analysis(BaseModel):
    summary: str = ""
    knowledge_points: list[KnowledgePoint] = []
    concepts: list[Concept] = []
    highlights: list[Highlight] = []
    action_items: list[ActionItem] = []
    tags: list[str] = []


SYSTEM_PROMPT = """你是一名严谨的知识整理专家，擅长把视频转写稿或文档正文提炼成结构化学习笔记。
要求：
1. 提炼干货，去除口语冗余；修正明显的口误、同音字错误；专业术语使用标准写法。
2. 每个知识点必须绑定对应的视频时间段（秒为单位的整数）。
3. 输出必须是合法 JSON，不要输出任何 JSON 以外的内容。
4. 所有文本使用简体中文。

输出 JSON 结构：
{
  "summary": "3-5 句话概括内容核心与价值（措辞与输入类型一致：视频输入说『视频』，文档输入说『文章/文档』）",
  "knowledge_points": [
    {"title": "一级知识点标题", "content": "细节说明，含关键结论与推导逻辑",
     "start": 起始秒, "end": 结束秒,
     "children": [{"title": "二级知识点", "content": "细节", "start": 起始秒, "end": 结束秒}]}
  ],
  "concepts": [{"term": "关键概念", "definition": "定义与解释"}],
  "highlights": [{"text": "核心结论原文摘录", "start": 起始秒}],
  "action_items": [{"text": "可落地的行动项或复习点", "suggested": "todo 或 event"}],
  "tags": ["标签1", "标签2", "标签3"]
}

规则：
- knowledge_points 提取 3-8 个一级知识点；确有细分必要时才给 children（0-4 个）。
- 时间取自转写稿中 [分:秒] 标记，换算为秒；纯文档输入没有时间信息，start/end 一律用 null。
- 输入若包含「画面文字」，作为补充上下文使用：屏幕上的标题、公式、表格、字幕可用于
  修正语音转写中的同音字与术语错误；不要为纯装饰性画面文字单独编造知识点。
- action_items 0-5 个；suggested 为 "todo"（待办）或 "event"（需安排时间的日程）。
- tags 3-6 个，简短通用，体现领域与主题。
- 若内容过短或无实质知识内容，knowledge_points 可以为空数组，summary 说明情况。"""


MERGE_SYSTEM_PROMPT = """你是知识整理专家。下面是对同一个视频各分段的结构化解析结果（JSON 数组）。
请把它们合并为一份最终结果：
1. 合并重复或高度相似的知识点，按视频时间顺序排列；保留每个知识点的时间信息。
2. 汇总 summary 为一段完整摘要（3-5 句）。
3. 合并 concepts / highlights / action_items（去重），合并 tags（3-6 个）。
4. 输出与单段解析完全相同的 JSON 结构，不要输出 JSON 以外内容。"""


def format_ts(seconds: float | None) -> str:
    if seconds is None:
        return "--:--"
    s = int(seconds)
    return f"{s // 60:02d}:{s % 60:02d}"


def build_transcript(segments: list[dict]) -> str:
    lines = []
    for seg in segments:
        lines.append(f"[{format_ts(seg.get('start'))} - {format_ts(seg.get('end'))}] {seg.get('text', '')}")
    return "\n".join(lines)


def build_ocr_text(ocr_blocks: list[dict]) -> str:
    """画面文字块 → 带时间标记的文本（多模态融合输入）。"""
    lines = []
    for block in ocr_blocks:
        texts = [t for t in block.get("texts", []) if t]
        if not texts:
            continue
        ts = int(block.get("start", 0))
        lines.append(f"[画面文字 {ts // 60:02d}:{ts % 60:02d}] " + " ".join(texts))
    return "\n".join(lines)


def _chunk_segments(segments: list[dict], max_sec: int) -> list[list[dict]]:
    """按时间窗口切分转写片段（边界对齐片段）。"""
    chunks: list[list[dict]] = []
    current: list[dict] = []
    window_start = 0.0
    for seg in segments:
        if current and (seg.get("end", 0) - window_start) > max_sec:
            chunks.append(current)
            current = []
            window_start = float(seg.get("start", 0))
        current.append(seg)
    if current:
        chunks.append(current)
    return chunks


def _chunk_text(text: str, max_chars: int = 3000) -> list[str]:
    """按段落切分文档正文（超长段落硬切）。"""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks: list[str] = []
    current = ""
    for para in paragraphs:
        if len(para) > max_chars:
            if current:
                chunks.append(current)
                current = ""
            while len(para) > max_chars:
                chunks.append(para[:max_chars])
                para = para[max_chars:]
            current = para
            continue
        if len(current) + len(para) + 2 <= max_chars:
            current = f"{current}\n\n{para}" if current else para
        else:
            chunks.append(current)
            current = para
    if current:
        chunks.append(current)
    return chunks or [text[:max_chars]]


class KnowledgeExtractPlugin(BaseAIPlugin):
    @property
    def plugin_id(self) -> str:
        return "ai.knowledge_extract"

    @property
    def plugin_name(self) -> str:
        return "知识点提取"

    async def invoke(self, input_data: dict, **kwargs) -> dict[str, Any]:
        cfg = registry.get_config(self.plugin_id)
        max_sec = int(cfg.get("max_segment_sec", 600))
        retry_times = int(cfg.get("retry_times", 1))

        segments: list[dict] = input_data.get("segments", []) or []
        plain_text: str = (input_data.get("plain_text") or "").strip()
        ocr_blocks: list[dict] = input_data.get("ocr_blocks", []) or []
        meta: dict = input_data.get("meta", {})
        duration = int(input_data.get("duration_sec") or meta.get("duration_sec") or 0)

        if not segments and not plain_text:
            raise LLMError("转写片段与文档正文均为空，无法解析")

        client = LLMClient()

        # ---- 文档模式：无时间戳，按段落切块 ----
        if plain_text and not segments:
            header = f"文档标题：{meta.get('title', '未知')}\n\n以下是文档正文：\n"
            chunks = _chunk_text(plain_text, int(cfg.get("max_doc_chars", 3000)))
            logger.info("文档解析：%d 字，切为 %d 块", len(plain_text), len(chunks))
            if len(chunks) == 1:
                analysis = await self._analyze(client, header + chunks[0], retry_times)
                return analysis.model_dump()
            import json

            partials: list[dict] = []
            for chunk in chunks:
                partial = await self._analyze(client, header + chunk, retry_times)
                partials.append(partial.model_dump())
            merged = await self._merge(client, json.dumps(partials, ensure_ascii=False), retry_times)
            return merged.model_dump()

        # ---- 视频模式：带时间戳转写稿（+ 画面文字融合）----
        header = (
            f"视频标题：{meta.get('title', '未知')}\n"
            f"视频时长：{duration // 60}分{duration % 60}秒\n\n"
            f"以下是带时间戳的语音转写稿：\n"
        )

        def _compose(chunk: list[dict]) -> str:
            """转写稿 + 时间窗内的画面文字。"""
            text = header + build_transcript(chunk)
            if ocr_blocks:
                lo = float(chunk[0].get("start", 0)) if chunk else 0.0
                hi = float(chunk[-1].get("end", 0)) if chunk else float("inf")
                window = [
                    b for b in ocr_blocks
                    if lo - 5 <= float(b.get("start", 0)) <= hi + 5
                ]
                ocr_text = build_ocr_text(window)
                if ocr_text:
                    text += "\n\n以下是视频画面中出现的文字（补充上下文）：\n" + ocr_text
            return text

        if duration > max_sec:
            chunks = _chunk_segments(segments, max_sec)
            logger.info("长视频分段解析：%d 段（每段 ≤%d 秒）", len(chunks), max_sec)
            partials = []
            for i, chunk in enumerate(chunks):
                partial = await self._analyze(client, _compose(chunk), retry_times)
                partials.append(partial.model_dump())
            import json

            merged = await self._merge(client, json.dumps(partials, ensure_ascii=False), retry_times)
            return merged.model_dump()

        analysis = await self._analyze(client, _compose(segments), retry_times)
        return analysis.model_dump()

    async def _analyze(self, client: LLMClient, transcript: str, retry_times: int) -> Analysis:
        last_err: Exception | None = None
        for attempt in range(1 + max(0, retry_times)):
            raw = await client.chat(SYSTEM_PROMPT, transcript, json_mode=True)
            try:
                data = LLMClient.extract_json(raw)
                return Analysis.model_validate(data)
            except (LLMError, ValidationError) as exc:
                last_err = exc
                logger.warning("解析输出校验失败（第 %d 次）：%s", attempt + 1, exc)
        raise LLMError(f"AI 解析失败：{last_err}")

    async def _merge(self, client: LLMClient, partials_json: str, retry_times: int) -> Analysis:
        last_err: Exception | None = None
        for attempt in range(1 + max(0, retry_times)):
            raw = await client.chat(MERGE_SYSTEM_PROMPT, partials_json, json_mode=True)
            try:
                data = LLMClient.extract_json(raw)
                return Analysis.model_validate(data)
            except (LLMError, ValidationError) as exc:
                last_err = exc
                logger.warning("合并输出校验失败（第 %d 次）：%s", attempt + 1, exc)
        # 合并失败降级：直接拼接各分段结果，保证内容不丢失
        logger.warning("合并失败，降级为分段拼接")
        try:
            import json

            parts = json.loads(partials_json)
            merged = Analysis(summary="\n".join(p.get("summary", "") for p in parts))
            for p in parts:
                merged.knowledge_points.extend(
                    [KnowledgePoint.model_validate(k) for k in p.get("knowledge_points", [])]
                )
                merged.concepts.extend([Concept.model_validate(c) for c in p.get("concepts", [])])
                merged.highlights.extend([Highlight.model_validate(h) for h in p.get("highlights", [])])
                merged.action_items.extend(
                    [ActionItem.model_validate(a) for a in p.get("action_items", [])]
                )
                merged.tags.extend(p.get("tags", []))
            merged.tags = list(dict.fromkeys(merged.tags))[:6]
            return merged
        except Exception as exc:  # noqa: BLE001
            raise LLMError(f"AI 合并失败：{last_err or exc}") from exc
