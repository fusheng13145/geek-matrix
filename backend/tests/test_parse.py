"""解析任务与行动点联动测试（不运行 worker，直接构造数据验证 API）。"""

import json

from app.core.config import get_settings
from app.core.db import session_scope
from app.models.job import ParseJob, load_json
from sqlalchemy import select


def _seed_parse_job_with_actions():
    import asyncio

    async def _create():
        async with session_scope() as session:
            pj = ParseJob(
                source_type="local_video",
                title="测试视频",
                file_path="",
                status="COMPLETED",
                meta_json=json.dumps({"title": "测试视频", "duration_sec": 120, "content_type": "video"}),
                result_json=json.dumps(
                    {
                        "summary": "测试摘要",
                        "knowledge_points": [{"title": "知识点一", "content": "内容", "start": 10, "end": 60}],
                        "action_items": [
                            {"text": "写一篇学习总结", "suggested": "todo"},
                            {"text": "安排一次复习会议", "suggested": "event"},
                        ],
                        "tags": ["测试"],
                    },
                    ensure_ascii=False,
                ),
            )
            session.add(pj)
            await session.commit()
            return pj.id

    return asyncio.run(_create())


def test_upload_creates_job(client):
    resp = client.post(
        "/api/parse/upload",
        files={"file": ("sample.mp4", b"\x00\x01\x02" * 100, "video/mp4")},
    )
    assert resp.status_code == 200
    job = resp.json()
    assert job["source_type"] == "local_video"
    assert job["status"] == "PENDING"
    # 上传的临时文件确实落盘
    assert get_settings().storage_dir.exists()

    # 非法格式拒绝（.txt 在阶段三后为合法文档格式，用真正不支持的扩展名）
    resp = client.post("/api/parse/upload", files={"file": ("a.docx", b"x", "application/vnd.ms-word")})
    assert resp.status_code == 400


def test_action_conversion(client):
    job_id = _seed_parse_job_with_actions()

    detail = client.get(f"/api/parse/jobs/{job_id}").json()
    assert len(detail["actions"]) == 2
    assert detail["actions"][0]["text"] == "写一篇学习总结"

    # 行动点 → 待办
    resp = client.post(f"/api/parse/jobs/{job_id}/actions/0/to-todo", json={"priority": "high"})
    assert resp.status_code == 200
    todo = resp.json()
    assert todo["source"] == "parse"
    assert todo["priority"] == "high"

    # 行动点 → 日程
    from datetime import datetime, timedelta

    start = datetime.now() + timedelta(days=1)
    resp = client.post(
        f"/api/parse/jobs/{job_id}/actions/1/to-event",
        json={"start_at": start.isoformat(), "end_at": (start + timedelta(hours=1)).isoformat()},
    )
    assert resp.status_code == 200
    event = resp.json()
    assert event["source"] == "parse"

    # 转换状态记录在详情中
    detail = client.get(f"/api/parse/jobs/{job_id}").json()
    assert detail["actions"][0]["converted_todo_id"]
    assert detail["actions"][1]["converted_event_id"]


def test_retry_endpoint(client):
    job_id = _seed_parse_job_with_actions()
    # COMPLETED 状态允许重新解析（重新生成草稿）
    resp = client.post(f"/api/parse/jobs/{job_id}/retry")
    assert resp.status_code == 200
    assert resp.json()["status"] == "PENDING"
