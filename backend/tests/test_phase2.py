"""阶段二测试：抖音链接匹配、导入去重、OCR 时间轴合并、标签对齐。"""

from app.plugins.sources.douyin import DouyinSourcePlugin
from app.plugins.ai.knowledge_extract import build_ocr_text
from app.worker.pipeline.ocr import _merge_timeline


# ---- 抖音链接提取 ----
def test_douyin_match_formats():
    plugin = DouyinSourcePlugin()
    # 完整链接
    assert plugin.match("https://www.douyin.com/video/7301234567890123456")
    # 短链
    assert plugin.match("https://v.douyin.com/iRNBhoXx/")
    # 分享口令（链接夹在文本中）
    text = "7.52 复制打开抖音，看看【XX的作品】一起学习吧 https://v.douyin.com/iRNBhoXx/ 😊"
    assert plugin.match(text)
    assert plugin.extract_url(text) == "https://v.douyin.com/iRNBhoXx/"
    # 非抖音链接
    assert not plugin.match("https://www.bilibili.com/video/BV1xx411c79H")
    assert not plugin.match("随便一段话没有链接")


def test_douyin_url_strip_trailing_punct():
    plugin = DouyinSourcePlugin()
    text = "看看这个 https://v.douyin.com/iRNBhoXx/，很有意思"
    assert plugin.extract_url(text) == "https://v.douyin.com/iRNBhoXx/"


# ---- OCR 时间轴合并 ----
def test_ocr_merge_timeline_dedupes_repeat_frames():
    frames = [
        {"start": 0, "texts": ["第一章", "Python 基础"]},
        {"start": 5, "texts": ["第一章", "Python 基础"]},  # 相同画面 → 跳过
        {"start": 10, "texts": ["变量与类型"]},
        {"start": 15, "texts": ["变量与类型", "a = 1"]},  # 部分重复 → 只保留新增
    ]
    text = _merge_timeline(frames)
    lines = text.split("\n")
    assert len(lines) == 3
    assert lines[0].startswith("[画面文字 00:00]")
    assert "第一章" in lines[0]
    assert "变量与类型" in lines[1]  # 首次出现行
    assert "a = 1" in lines[2]  # 重复的「变量与类型」不再重复出现
    assert len([l for l in lines if "第一章" in l]) == 1
    assert len([l for l in lines if "变量与类型" in l]) == 1


def test_build_ocr_text():
    blocks = [
        {"start": 83, "texts": ["核心公式", "E=mc2"]},
        {"start": 100, "texts": []},  # 空块跳过
    ]
    text = build_ocr_text(blocks)
    assert "[画面文字 01:23] 核心公式 E=mc2" in text
    assert "01:40" not in text


# ---- 标签对齐 ----
async def test_tag_alignment(sync_engine):
    from sqlalchemy import select

    from app.core.db import session_scope
    from app.models.note import Tag
    from app.services.note_service import _norm_tag, ensure_tags

    async with session_scope() as session:
        first = await ensure_tags(session, ["PyThon"])
        second = await ensure_tags(session, ["python 编程"])  # 规范化后互为包含 → 对齐
        third = await ensure_tags(session, ["Python"])  # 精确重复
        assert first[0].id == second[0].id == third[0].id

        names = (await session.execute(select(Tag.name))).scalars().all()
        norm_names = [_norm_tag(n) for n in names]
        assert norm_names.count("python") == 1  # 不产生碎片化重复标签


# ---- 导入去重（URL + 哈希）----
def test_import_dedupe_and_routing(client):
    # 不支持的链接
    resp = client.post("/api/parse/import", json={"url": "https://example.com/video/1"})
    # 阶段三后普通网页会被 webclip 插件接管 → 不再 400
    assert resp.status_code == 200

    # 抖音链接导入成功（worker 不会真的下载——测试只验证任务创建）
    resp = client.post(
        "/api/parse/import",
        json={"url": "看看这个 https://v.douyin.com/iRNBhoXx/ 很不错"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["message"] == ""  # 单链接导入无额外提示
    job = body["jobs"][0]
    assert job["source_type"] == "douyin"
    assert job["source_url"] == "https://v.douyin.com/iRNBhoXx/"
    assert job["status"] == "PENDING"
    assert job["duplicate"] is False

    # 重复导入 → 返回已有任务
    resp2 = client.post("/api/parse/import", json={"url": "https://v.douyin.com/iRNBhoXx/"})
    assert resp2.status_code == 200
    assert resp2.json()["jobs"][0]["id"] == job["id"]
    assert resp2.json()["jobs"][0]["duplicate"] is True
    assert "已有导入记录" in resp2.json()["message"]


def test_upload_hash_dedupe(client):
    content = b"\x11\x22\x33" * 2048
    resp1 = client.post("/api/parse/upload", files={"file": ("a.mp4", content, "video/mp4")})
    assert resp1.status_code == 200
    # 未完成的任务不做哈希复用（还是 PENDING）→ 第二次上传创建新任务
    resp2 = client.post("/api/parse/upload", files={"file": ("b.mp4", content, "video/mp4")})
    assert resp2.status_code == 200
    assert resp2.json()["duplicate"] is False
    assert resp2.json()["id"] != resp1.json()["id"]


def test_media_endpoint_range(client):
    import asyncio

    from app.core.db import session_scope
    from app.models.job import ParseJob

    async def _seed():
        async with session_scope() as session:
            pj = ParseJob(
                source_type="local_video", title="media", file_path="", status="COMPLETED"
            )
            session.add(pj)
            await session.commit()
            return pj.id

    job_id = asyncio.run(_seed())
    # 无文件 → 404
    assert client.get(f"/api/parse/jobs/{job_id}/media").status_code == 404
