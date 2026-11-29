"""Pipeline 单元测试：长视频分段、JSON 提取、Markdown 笔记生成、队列重试。"""

import json

import pytest

from app.plugins.ai.knowledge_extract import (
    Analysis,
    KnowledgeExtractPlugin,
    _chunk_segments,
    build_transcript,
    format_ts,
)
from app.plugins.ai.llm import LLMClient, LLMError
from app.worker.pipeline.note_build import build_markdown


@pytest.fixture(autouse=True)
def _preload_registry(monkeypatch):
    """单元测试不连数据库，直接向注册中心注入内存配置。"""
    from app.plugins.framework.registry import registry

    monkeypatch.setattr(
        registry,
        "_configs",
        {
            "ai.llm": {"base_url": "http://localhost:11434/v1", "model": "test", "temperature": 0.3},
            "ai.asr": {"model_size": "tiny"},
            "ai.knowledge_extract": {"max_segment_sec": 600, "retry_times": 1},
        },
        raising=False,
    )
    monkeypatch.setattr(registry, "_loaded", True, raising=False)
    monkeypatch.setattr(registry, "_enabled", {"ai.knowledge_extract": True}, raising=False)


# ---- 长视频分段 ----
def test_chunk_segments_boundary():
    segments = [{"start": i * 100.0, "end": (i + 1) * 100.0, "text": f"段{i}", "confidence": 0.9} for i in range(15)]
    chunks = _chunk_segments(segments, max_sec=600)
    # 每段约 600 秒，边界对齐片段
    assert len(chunks) >= 2
    assert sum(len(c) for c in chunks) == 15
    for chunk in chunks:
        assert chunk[0]["start"] >= chunks[0][0]["start"]


def test_format_ts_and_transcript():
    assert format_ts(83) == "01:23"
    assert format_ts(None) == "--:--"
    text = build_transcript([{"start": 0, "end": 5, "text": "你好"}])
    assert text == "[00:00 - 00:05] 你好"


# ---- JSON 稳健提取 ----
def test_extract_json_variants():
    assert LLMClient.extract_json('{"a": 1}') == {"a": 1}
    assert LLMClient.extract_json('```json\n{"a": 2}\n```') == {"a": 2}
    assert LLMClient.extract_json('前缀说明\n{"a": 3} 后缀') == {"a": 3}
    with pytest.raises(LLMError):
        LLMClient.extract_json("完全不是 JSON")


# ---- 输出校验 ----
def test_analysis_validation():
    data = {
        "summary": "摘要",
        "knowledge_points": [{"title": "知识点", "start": 10, "end": 20, "children": [{"title": "子知识点"}]}],
        "concepts": [{"term": "概念", "definition": "定义"}],
        "highlights": [{"text": "金句", "start": 30}],
        "action_items": [{"text": "行动项", "suggested": "event"}],
        "tags": ["tag1", "tag2"],
    }
    analysis = Analysis.model_validate(data)
    assert analysis.knowledge_points[0].children[0].title == "子知识点"
    assert analysis.action_items[0].suggested == "event"


# ---- 知识点提取插件：mock LLM（保留静态方法 extract_json 可用）----
def make_mock_llm(payload: dict):
    class _MockLLM(LLMClient):
        def __init__(self):  # noqa: ANN204
            self.payload = payload

        async def chat(self, system: str, user: str, json_mode: bool = False) -> str:  # noqa: ARG002
            return json.dumps(self.payload, ensure_ascii=False)

        async def chat_json(self, system: str, user: str) -> dict:
            return json.loads(await self.chat(system, user))

    return _MockLLM


async def test_invoke_short_video(monkeypatch):
    payload = {
        "summary": "测试",
        "knowledge_points": [{"title": "点", "start": 0, "end": 10}],
        "tags": ["t"],
        "action_items": [{"text": "复习", "suggested": "todo"}],
    }
    plugin = KnowledgeExtractPlugin()
    monkeypatch.setattr(
        "app.plugins.ai.knowledge_extract.LLMClient", make_mock_llm(payload)
    )
    segments = [{"start": 0.0, "end": 120.0, "text": "内容", "confidence": 0.9}]
    result = await plugin.invoke({"segments": segments, "duration_sec": 120, "meta": {"title": "视频"}})
    assert result["summary"] == "测试"
    assert result["action_items"][0]["suggested"] == "todo"


async def test_invoke_long_video_merge(monkeypatch):
    payload = {
        "summary": "合并结果",
        "knowledge_points": [{"title": "点", "start": 0, "end": 100}],
        "tags": ["t"],
    }
    plugin = KnowledgeExtractPlugin()
    monkeypatch.setattr(
        "app.plugins.ai.knowledge_extract.LLMClient", make_mock_llm(payload)
    )
    segments = [{"start": i * 60.0, "end": (i + 1) * 60.0, "text": "x" * 50, "confidence": 0.9} for i in range(12)]
    result = await plugin.invoke({"segments": segments, "duration_sec": 720, "meta": {"title": "长视频"}})
    assert result["summary"] == "合并结果"


# ---- Markdown 笔记生成 ----
def test_build_markdown_template():
    meta = {"title": "示例视频", "source_type": "local_video", "author": "作者", "duration_sec": 600}
    analysis = {
        "summary": "这是摘要",
        "knowledge_points": [
            {"title": "一级知识点", "content": "说明", "start": 60, "end": 120,
             "children": [{"title": "二级", "content": "细节", "start": 90, "end": 120}]}
        ],
        "concepts": [{"term": "概念A", "definition": "解释A"}],
        "highlights": [{"text": "结论", "start": 100}],
        "action_items": [{"text": "行动一", "suggested": "todo"}],
        "tags": ["编程", "python"],
    }
    md = build_markdown(meta, analysis)
    assert "# 示例视频" in md
    assert "> 来源：本地文件 | 作者：作者 | 时长：10:00" in md
    assert "## 核心摘要" in md
    assert "### 1. 一级知识点 [01:00 - 02:00]" in md
    assert "- **二级** [01:30 - 02:00]：细节" in md
    assert "- [ ] 行动一" in md
    assert "#编程 #python" in md


def test_build_markdown_degraded():
    md = build_markdown({"title": "x"}, {"summary": "", "degraded": True})
    assert "降级模式" in md
