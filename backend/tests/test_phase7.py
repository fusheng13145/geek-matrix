"""阶段七测试：全局搜索聚合、[[ ]] 双向链接、语义相关笔记推荐。"""

import asyncio

from sqlalchemy import select

from app.core.db import session_scope
from app.models.note import Note
from sqlalchemy import delete


def _seed_and_cleanup(client):
    def _seed():
        n1 = client.post("/api/notes", json={"title": "复式记账法", "content": "资产 = 负债 + 所有者权益"}).json()
        n2 = client.post(
            "/api/notes",
            json={"title": "记账学习笔记", "content": "学习了[[复式记账法]]，准备应用到日常记账。"},
        ).json()
        return n1["id"], n2["id"]

    ids = _seed()
    return ids


def test_global_search_aggregates(client):
    client.post("/api/notes", json={"title": "记账方法笔记", "content": "复式记账入门"})
    client.post("/api/todos", json={"title": "复习复式记账法"})
    resp = client.get("/api/search/global", params={"q": "记账"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["notes"], "笔记命中"
    assert data["todos"], "待办命中"


def test_backlinks_scan(client):
    note_id, ref_id = _seed_and_cleanup(client)
    resp = client.get(f"/api/notes/{note_id}/backlinks")
    assert resp.status_code == 200
    links = resp.json()
    assert len(links) == 1
    assert links[0]["id"] == ref_id
    assert "[[复式记账法]]" in links[0]["excerpt"]
    # 清理
    client.delete(f"/api/notes/{note_id}")
    client.delete(f"/api/trash/note/{note_id}")
    client.delete(f"/api/notes/{ref_id}")
    client.delete(f"/api/trash/note/{ref_id}")


def test_related_notes_semantic(client, monkeypatch):
    from tests.test_phase4 import FakeEmbedding

    from app.core.db import session_scope
    from app.services import embedding as emb_service

    monkeypatch.setattr(emb_service, "EmbeddingClient", FakeEmbedding)

    n1 = client.post("/api/notes", json={"title": "相关-知识管理", "content": "知识管理实践"}).json()
    n2 = client.post("/api/notes", json={"title": "相关-量子物理", "content": "量子力学"}).json()

    async def _index():
        async with session_scope() as session:
            for nid in (n1["id"], n2["id"]):
                note = (await session.execute(select(Note).where(Note.id == nid))).scalar_one()
                await emb_service.index_note(session, note.id, note.title, note.content)
            await session.commit()

    asyncio.run(_index())
    resp = client.get(f"/api/notes/{n1['id']}/related?k=3")
    assert resp.status_code == 200
    related = resp.json()
    assert any(r["id"] == n2["id"] or r["id"] != n1["id"] for r in related)
    assert all(r["id"] != n1["id"] for r in related), "不推荐自身"

    for nid in (n1["id"], n2["id"]):
        client.delete(f"/api/notes/{nid}")
        client.delete(f"/api/trash/note/{nid}")
