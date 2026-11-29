"""视频解析 pipeline 编排：六状态流转 + 按产物断点续传 + 导入去重。

步骤：内容落盘(内容源插件) → 哈希去重 → 音频提取 → OCR 画面文字
      → ASR 转写 → AI 解析(融合 OCR) → 笔记生成
每步产物持久化（文件/DB 字段），失败重试时自动跳过已完成步骤。
"""

import hashlib
import json
import logging
import shutil
from datetime import datetime
from pathlib import Path

from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import session_scope
from app.models.base import ParseStatus
from app.models.job import ParseJob, load_json
from app.plugins.ai.knowledge_extract import KnowledgeExtractPlugin, build_ocr_text, build_transcript
from app.plugins.ai.llm import LLMError
from app.plugins.framework.registry import registry
from app.plugins.framework.tracking import track_plugin_call
from app.worker.pipeline import audio as audio_step
from app.worker.pipeline import note_build, ocr as ocr_step, transcribe

logger = logging.getLogger(__name__)


class ParseError(RuntimeError):
    pass


def _job_storage(parse_job_id: str) -> dict[str, Path]:
    storage = get_settings().storage_dir
    return {
        "videos": storage / "videos" / parse_job_id,
        "audio": storage / "audio" / f"{parse_job_id}.wav",
        "frames": storage / "frames" / parse_job_id,
        "transcript": storage / "transcripts" / f"{parse_job_id}.json",
        "ocr": storage / "transcripts" / f"{parse_job_id}_ocr.json",
    }


def _sha256(file_path: str) -> str:
    digest = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


async def _fetch_job(parse_job_id: str) -> tuple[str, str, str, dict]:
    """读取任务当前状态：(file_path, full_text, ocr_text, meta)。"""
    async with session_scope() as session:
        pj = (
            await session.execute(select(ParseJob).where(ParseJob.id == parse_job_id))
        ).scalar_one()
        return pj.file_path, pj.full_text, pj.ocr_text, load_json(pj.meta_json, {}) or {}


async def _set_status(parse_job_id: str, status: ParseStatus, **fields) -> None:
    async with session_scope() as session:
        pj = (
            await session.execute(select(ParseJob).where(ParseJob.id == parse_job_id))
        ).scalar_one()
        pj.status = status
        for k, v in fields.items():
            setattr(pj, k, v)
        await session.commit()


def _pick_plugin(pj: ParseJob):
    """按任务选择内容源插件：优先 source_type 精确匹配，其次 URL 路由，最后本地插件。"""
    if pj.source_type:
        for pid in (f"source.{pj.source_type}", pj.source_type):
            if registry.is_enabled(pid) and registry.instance(pid):
                return registry.instance(pid)
    routed = registry.route_source(pj.source_url or pj.file_path or "")
    if routed is not None and registry.is_enabled(routed.plugin_id):
        return routed
    return registry.instance("source.local_video")


async def run_parse_job(parse_job_id: str) -> None:
    logger.info("开始解析任务：%s", parse_job_id)
    dirs = _job_storage(parse_job_id)

    # ---- 1. 内容落盘（内容源插件 fetch：下载/归位 + 元信息探测），产物：file_path + meta_json ----
    file_path, _, _, meta = await _fetch_job(parse_job_id)
    if not meta or not file_path or not Path(file_path).exists():
        await _set_status(parse_job_id, ParseStatus.EXTRACTING)
        async with session_scope() as session:
            pj = (
                await session.execute(select(ParseJob).where(ParseJob.id == parse_job_id))
            ).scalar_one()
            plugin = _pick_plugin(pj)
            if plugin is None:
                raise ParseError("没有可用的内容源插件")
            input_str = (
                pj.file_path
                if pj.file_path and Path(pj.file_path).exists()
                else (pj.source_url or pj.file_path)
            )
            item = await track_plugin_call(
                plugin.plugin_id, lambda: plugin.fetch(input_str, str(dirs["videos"]))
            )
            pj.file_path = item.local_file_path
            pj.title = pj.title or item.title
            pj.meta_json = json.dumps(
                {
                    # 任务标题（导入时给定）优先于内容源探测标题（可能来自临时文件名）
                    "title": pj.title or item.title,
                    "author": item.author,
                    "source_url": item.source_url or pj.source_url,
                    "source_type": item.source_type,
                    "duration_sec": item.duration_sec,
                    "content_type": item.content_type,
                    **item.raw_data,
                },
                ensure_ascii=False,
            )
            await session.commit()
        file_path, _, _, meta = await _fetch_job(parse_job_id)

    # ---- 1.5 内容哈希去重：同内容已完成任务直接复用其笔记 ----
    content_hash = _sha256(file_path)
    async with session_scope() as session:
        pj = (
            await session.execute(select(ParseJob).where(ParseJob.id == parse_job_id))
        ).scalar_one()
        pj.content_hash = content_hash
        await session.commit()

        dup = (
            await session.execute(
                select(ParseJob)
                .where(
                    ParseJob.content_hash == content_hash,
                    ParseJob.status == ParseStatus.COMPLETED,
                    ParseJob.id != parse_job_id,
                    ParseJob.result_note_id.isnot(None),
                )
                .limit(1)
            )
        ).scalar_one_or_none()
        if dup is not None:
            logger.info("内容与任务 %s 重复，复用其解析结果", dup.id[:8])
            pj.result_note_id = dup.result_note_id
            pj.result_json = dup.result_json
            pj.full_text = dup.full_text
            pj.ocr_text = dup.ocr_text
            if not pj.title:
                pj.title = dup.title
            pj.status = ParseStatus.COMPLETED
            pj.finished_at = datetime.now()
            await session.commit()
            return

    # ---- 2/3. 按内容类型分流：video/audio 走音视频链路，text 走纯文档链路 ----
    content_type = meta.get("content_type", "video")
    segments: list[dict] = []
    plain_text = ""
    ocr_data: dict = {"frames": [], "text": ""}

    if content_type == "text":
        # 文档导入：fetch 阶段已抽取正文为 raw.txt，无时间戳，直接进入 AI 解析
        await _set_status(parse_job_id, ParseStatus.ANALYZING)
        plain_text = Path(file_path).read_text(encoding="utf-8")
        if not plain_text.strip():
            raise ParseError("文档内容为空，无法解析")
        full_text = plain_text
    else:
        # ---- 音频提取，产物：audio/{id}.wav ----
        audio_path = dirs["audio"]
        if not audio_path.exists():
            await _set_status(parse_job_id, ParseStatus.EXTRACTING)
            if content_type == "video":
                await audio_step.extract_audio(file_path, str(audio_path))
            elif content_type == "audio":
                audio_path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(file_path, audio_path)

        # ---- OCR 画面文字（仅视频且 ai.ocr 启用），产物：transcripts/{id}_ocr.json ----
        ocr_data = ocr_step.load_ocr(str(dirs["ocr"])) or {"frames": [], "text": ""}
        ocr_enabled = bool(registry.get_config("ai.ocr").get("enabled", True)) and registry.is_enabled("ai.ocr")
        if ocr_data.get("text") == "" and content_type == "video" and ocr_enabled:
            await _set_status(parse_job_id, ParseStatus.EXTRACTING)
            try:
                ocr_data = await track_plugin_call(
                    "ai.ocr",
                    lambda: ocr_step.run_ocr(file_path, str(dirs["frames"]), str(dirs["ocr"])),
                )
            except Exception as exc:  # noqa: BLE001 OCR 失败降级：仅用语音继续
                logger.warning("OCR 失败（%s），降级为纯语音解析", exc)
                ocr_data = {"frames": [], "text": ""}

        # ---- ASR 转写，产物：transcripts/{id}.json ----
        transcript_data = transcribe.load_transcript(str(dirs["transcript"]))
        if transcript_data is None:
            await _set_status(parse_job_id, ParseStatus.TRANSCRIBING)
            segments, info = await track_plugin_call(
                "ai.asr", lambda: transcribe.transcribe(str(audio_path))
            )
            await transcribe.save_transcript(segments, info, str(dirs["transcript"]))
            transcript_data = (segments, info)
        segments, _info = transcript_data
        if not segments:
            raise ParseError("转写结果为空：视频可能没有可识别的语音内容")
        full_text = build_transcript(segments)

    # ---- 4. AI 知识点解析（融合画面文字 / 文档正文），产物：result_json（失败降级保留原文） ----
    already_analyzed = False
    async with session_scope() as session:
        pj = (
            await session.execute(select(ParseJob).where(ParseJob.id == parse_job_id))
        ).scalar_one()
        if not pj.full_text:
            pj.full_text = full_text
        if ocr_data.get("text") and not pj.ocr_text:
            pj.ocr_text = ocr_data["text"]
        already_analyzed = bool(pj.result_json)
        await session.commit()

    if not already_analyzed:
        await _set_status(parse_job_id, ParseStatus.ANALYZING)
        plugin = KnowledgeExtractPlugin()
        invoke_input = {
            "duration_sec": int(meta.get("duration_sec") or 0),
            "meta": meta,
        }
        if plain_text:
            invoke_input["plain_text"] = plain_text
        else:
            invoke_input.update({"segments": segments, "ocr_blocks": ocr_data.get("frames", [])})
        try:
            analysis = await track_plugin_call(
                "ai.knowledge_extract", lambda: plugin.invoke(invoke_input)
            )
        except Exception as exc:  # noqa: BLE001 容错降级：保留原始数据不阻塞沉淀
            logger.warning("AI 解析失败（%s），降级保留转写原文", exc)
            analysis = {
                "summary": f"AI 解析未能完成（{exc}）。本笔记以降级模式生成，仅保留转写原文。",
                "knowledge_points": [],
                "concepts": [],
                "highlights": [],
                "action_items": [],
                "tags": [],
                "degraded": True,
            }
        async with session_scope() as session:
            pj = (
                await session.execute(select(ParseJob).where(ParseJob.id == parse_job_id))
            ).scalar_one()
            pj.result_json = json.dumps(analysis, ensure_ascii=False)
            await session.commit()

    # ---- 5. 笔记生成，产物：result_note_id ----
    async with session_scope() as session:
        pj = (
            await session.execute(select(ParseJob).where(ParseJob.id == parse_job_id))
        ).scalar_one()
        pj.status = ParseStatus.ANALYZING
        if pj.result_note_id is None:
            analysis = load_json(pj.result_json, {}) or {}
            note = await note_build.save_note(
                session, pj, meta, analysis, degraded=bool(analysis.get("degraded"))
            )
            pj.result_note_id = note.id
        pj.status = ParseStatus.COMPLETED
        pj.finished_at = datetime.now()
        await session.commit()

    # ---- 消息推送（可选工具插件，失败不影响主流程）----
    try:
        if registry.is_enabled("tool.bark") and bool(
            registry.get_config("tool.bark").get("notify_on_complete", True)
        ):
            bark = registry.instance("tool.bark")
            if bark is not None:
                await track_plugin_call(
                    "tool.bark",
                    lambda: bark.run({"title": "解析完成", "body": f"「{meta.get('title', '')}」已生成笔记"}),
                )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Bark 推送失败（忽略）：%s", exc)

    logger.info("解析任务完成：%s", parse_job_id)


async def process_parse_job(parse_job_id: str) -> None:
    """对外入口：捕获异常 → FAILED 状态 + 抛出供队列层决定重试。"""
    try:
        await run_parse_job(parse_job_id)
    except Exception as exc:  # noqa: BLE001
        logger.exception("解析任务失败：%s", parse_job_id)
        async with session_scope() as session:
            pj = (
                await session.execute(select(ParseJob).where(ParseJob.id == parse_job_id))
            ).scalar_one_or_none()
            if pj is not None:
                pj.status = ParseStatus.FAILED
                pj.error_msg = str(exc)[:2000]
                await session.commit()
        raise
