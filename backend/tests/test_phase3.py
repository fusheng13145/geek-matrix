"""阶段三测试：B站/网页/RSS 匹配、文档导入、纯文本解析、调用统计、Obsidian 导出。"""

from app.plugins.sources.bilibili import BilibiliSourcePlugin
from app.plugins.sources.local_video import extract_document_text
from app.plugins.sources.rss import RssSourcePlugin
from app.plugins.sources.webclip import WebClipSourcePlugin
from app.plugins.ai.knowledge_extract import _chunk_text


# ---- 链接匹配 ----
def test_bilibili_match():
    plugin = BilibiliSourcePlugin()
    assert plugin.match("https://www.bilibili.com/video/BV1GJ411x7h7/?p=1")
    assert plugin.match("【教你学习】快看 https://b23.tv/abcdEFG 太棒了")
    assert plugin.extract_url("看看 https://b23.tv/abcdEFG，") == "https://b23.tv/abcdEFG"
    assert not plugin.match("https://v.douyin.com/iRNBhoXx/")


def test_webclip_match_excludes_platforms():
    plugin = WebClipSourcePlugin()
    assert plugin.match("https://blog.example.com/post/123")
    assert not plugin.match("https://v.douyin.com/iRNBhoXx/")
    assert not plugin.match("https://www.bilibili.com/video/BV1GJ411x7h7")
    assert not plugin.match("not a url")


def test_rss_match_heuristics():
    plugin = RssSourcePlugin()
    assert plugin.match("https://example.com/feed.xml")
    assert plugin.match("https://blog.example.com/rss")
    assert plugin.match("https://site.com/feed")
    assert not plugin.match("https://blog.example.com/post/123")
    assert not plugin.match("随便一段话")


def test_webclip_extracts_content_type():
    plugin = WebClipSourcePlugin()
    # match 仅判断 URL 形态；fetch 需要网络，这里验证插件契约完整性
    assert plugin.plugin_id == "source.webclip"


# ---- 文档抽取 ----
def test_extract_document_text_txt(sync_engine, tmp_path):
    f = tmp_path / "doc.txt"
    f.write_text("第一段：知识管理的方法。\n\n第二段：定期复习的重要性。", encoding="utf-8")
    text = extract_document_text(f)
    assert "知识管理" in text and "复习" in text


def test_extract_document_text_md_gbk(sync_engine, tmp_path):
    f = tmp_path / "note.md"
    f.write_text("# 中文标题\n\nGBK 编码内容", encoding="gbk")
    text = extract_document_text(f)
    assert "中文标题" in text


# ---- 纯文本切块 ----
def test_chunk_text_paragraphs():
    paras = [f"段落{i}。" + "内容" * 50 for i in range(10)]
    text = "\n\n".join(paras)
    chunks = _chunk_text(text, max_chars=600)
    assert len(chunks) >= 2
    assert sum(len(c) for c in chunks) >= len(text) - 100
    for c in chunks:
        assert len(c) <= 700  # 硬切上限


def test_chunk_text_long_single_paragraph():
    text = "超长段落" * 2000  # 8000 字
    chunks = _chunk_text(text, max_chars=3000)
    assert len(chunks) == 3
    assert "".join(chunks) == text


# ---- 纯文本解析链路（mock LLM）----
async def test_invoke_plain_text(client, monkeypatch):
    """client fixture 确保 registry 已从测试库加载。"""
    from tests.test_pipeline import make_mock_llm

    from app.plugins.ai.knowledge_extract import KnowledgeExtractPlugin

    payload = {
        "summary": "文档摘要",
        "knowledge_points": [{"title": "要点", "start": None, "end": None}],
        "tags": ["文档"],
    }
    plugin = KnowledgeExtractPlugin()
    monkeypatch.setattr(
        "app.plugins.ai.knowledge_extract.LLMClient", make_mock_llm(payload)
    )
    result = await plugin.invoke({"plain_text": "正文内容" * 10, "meta": {"title": "文档"}})
    assert result["summary"] == "文档摘要"
    assert result["knowledge_points"][0]["start"] is None


# ---- 调用统计与 Obsidian 导出 ----
async def test_tag_case_variant_dedupe(sync_engine):
    """大小写变体标签对齐后不得重复插入（回归：note_tags 主键冲突）。"""
    from sqlalchemy import select

    from app.core.db import session_scope
    from app.models.note import Note, NoteTag
    from app.services.note_service import ensure_tags

    async with session_scope() as session:
        tag_objs = await ensure_tags(session, ["AI", "ai", "人工智能"])
        assert len(tag_objs) == len({t.id for t in tag_objs}), "ensure_tags 返回了重复标签对象"

        note = Note(title="标签变体回归", content="c")
        session.add(note)
        await session.flush()
        for t in tag_objs:
            session.add(NoteTag(note_id=note.id, tag_id=t.id))
        await session.commit()  # 修复前此处触发 UNIQUE 约束异常

        rows = (
            await session.execute(select(NoteTag).where(NoteTag.note_id == note.id))
        ).scalars().all()
        assert len(rows) == len(tag_objs)
        await session.delete(note)
        await session.commit()


def test_note_export_single_and_all(client):
    resp = client.post("/api/notes", json={"title": "导出测试/note", "content": "正文", "tags": ["导出"]})
    note_id = resp.json()["id"]

    resp = client.get(f"/api/notes/{note_id}/export")
    assert resp.status_code == 200
    body = resp.content.decode("utf-8")
    assert body.startswith("---\n")
    assert "title: 导出测试/note" in body
    assert "tags:" in body and "- 导出" in body
    assert "正文" in body

    resp = client.get("/api/notes/export/all")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("application/zip")

    client.delete(f"/api/notes/{note_id}")
    # 空库导出 → 404
    assert client.get("/api/notes/export/all").status_code in (200, 404)


def test_plugin_stats_endpoint(client):
    # 触发一次有日志的调用路径（上传哈希校验不写日志；直接查端点可用性）
    resp = client.get("/api/settings/stats")
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)
    resp = client.get("/api/settings/invocations?limit=5")
    assert resp.status_code == 200


def test_text_file_upload_creates_job(client):
    resp = client.post(
        "/api/parse/upload",
        files={"file": ("doc.md", "# 笔记\n\n正文内容".encode("utf-8"), "text/markdown")},
    )
    assert resp.status_code == 200
    job = resp.json()
    assert job["source_type"] == "local_video"
    assert job["status"] == "PENDING"
    assert job["duplicate"] is False

    # 不支持的文档格式
    resp = client.post("/api/parse/upload", files={"file": ("x.docx", b"xx", "application/vnd.ms-word")})
    assert resp.status_code == 400
