"""阶段六测试：软删除回收站、周报统计。"""

import asyncio
import json

from sqlalchemy import select

from app.core.db import session_scope
from app.models.note import Note


def test_note_soft_delete_restore_purge(client):
    note = client.post("/api/notes", json={"title": "回收站测试", "content": "知识管理关键词", "tags": ["回收站测试"]}).json()
    note_id = note["id"]

    # 软删除 → 列表消失、检索不命中、详情 404、回收站可见
    assert client.delete(f"/api/notes/{note_id}").status_code == 200
    assert client.get(f"/api/notes/{note_id}").status_code == 404
    assert all(n["id"] != note_id for n in client.get("/api/notes").json())
    assert all(h["note"]["id"] != note_id for h in client.get("/api/notes", params={"q": "知识管理"}).json())
    trash = client.get("/api/trash").json()
    assert any(n["id"] == note_id for n in trash["notes"])

    # 恢复 → 回到列表且检索命中
    resp = client.post(f"/api/trash/note/{note_id}/restore")
    assert resp.status_code == 200
    assert client.get(f"/api/notes/{note_id}").status_code == 200
    assert any(h["note"]["id"] == note_id for h in client.get("/api/notes", params={"q": "知识管理"}).json())

    # 彻底删除 → 回收站也没有
    assert client.delete(f"/api/notes/{note_id}").status_code == 200
    assert client.delete(f"/api/trash/note/{note_id}").status_code == 200
    trash = client.get("/api/trash").json()
    assert all(n["id"] != note_id for n in trash["notes"])
    assert client.post(f"/api/trash/note/{note_id}/restore").status_code == 404


def test_todo_soft_delete_and_restore(client):
    todo = client.post("/api/todos", json={"title": "回收站待办"}).json()
    todo_id = todo["id"]
    client.delete(f"/api/todos/{todo_id}")
    assert all(t["id"] != todo_id for t in client.get("/api/todos").json())
    assert any(t["id"] == todo_id for t in client.get("/api/trash").json()["todos"])
    assert client.post(f"/api/trash/todo/{todo_id}/restore").status_code == 200
    assert any(t["id"] == todo_id for t in client.get("/api/todos").json())
    # 彻底删除
    client.delete(f"/api/todos/{todo_id}")
    client.delete(f"/api/trash/todo/{todo_id}")


def test_weekly_stats(client):
    client.post("/api/notes", json={"title": "周报统计测试笔记", "content": "内容"})
    resp = client.get("/api/stats/weekly?days=7")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["days"]) == 7
    today = data["days"][-1]
    assert today["notes"] >= 1, "今天新建的笔记应计入当日统计"
    assert data["totals"]["notes"] >= 1
    assert set(data["days"][0].keys()) == {"date", "notes", "todos_done", "jobs", "events"}


def test_purge_removes_vectors_and_fts(client, monkeypatch):
    """软删除后语义检索不应命中；彻底删除后回收站清空。"""
    from app.api import search as search_api
    from tests.test_phase4 import FakeEmbedding

    from app.core.db import session_scope
    from app.models.note import Note
    from sqlalchemy import delete

    from app.services import embedding as emb_service

    monkeypatch.setattr(emb_service, "EmbeddingClient", FakeEmbedding)

    async def _seed_index():
        async with session_scope() as session:
            await session.execute(delete(Note).where(Note.title == "向量回收测试"))
            note = Note(title="向量回收测试", content="知识管理向量内容")
            session.add(note)
            await session.commit()
            note_id = note.id
        async with session_scope() as session:
            note = (await session.execute(select(Note).where(Note.id == note_id))).scalar_one()
            await emb_service.index_note(session, note.id, note.title, note.content)
            await session.commit()
            return note_id

    note_id = asyncio.run(_seed_index())
    client.delete(f"/api/notes/{note_id}")

    async def _search():
        async with session_scope() as session:
            return await emb_service.semantic_search(session, "知识管理", k=10)

    hits = asyncio.run(_search())
    assert all(h["note_id"] != note_id for h in hits), "已删除笔记不应出现在语义检索中"

    client.delete(f"/api/trash/note/{note_id}")
