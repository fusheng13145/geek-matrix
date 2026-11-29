"""阶段四测试：切块、语义检索、RAG、艾宾浩斯复习、闪卡、翻译、思维导图。"""

import asyncio
import hashlib
import re
from datetime import date, timedelta

from sqlalchemy import select

from app.plugins.ai.knowledge_extract import KnowledgeExtractPlugin
from app.services.embedding import chunk_content
from app.services.review import EBBINGHAUS_INTERVALS, ensure_for_note, next_due


def test_chunk_content_splits_by_headings():
    md = "# 标题\n\n## 第一章\n内容一。" + "详" * 100 + "\n\n## 第二章\n内容二。" + "节" * 100
    chunks = chunk_content("标题", md, chunk_chars=120, overlap=0)
    assert len(chunks) >= 2
    assert any("第一章" in c for c in chunks)
    assert any("第二章" in c for c in chunks)


def test_chunk_content_empty():
    assert chunk_content("t", "   ") == []


def test_ebbinghaus_transitions():
    assert EBBINGHAUS_INTERVALS == [1, 2, 4, 7, 15]
    today = date(2026, 11, 29)
    assert next_due(0, today) == today + timedelta(days=1)
    assert next_due(4, today) == today + timedelta(days=15)
    assert next_due(9, today) == today + timedelta(days=15)  # 越界兜底


# ---- 确定性假向量：字符级哈希投影（同主题文本向量相近）----
class FakeEmbedding:
    async def embed(self, texts: list[str]) -> list[list[float]]:
        vectors = []
        for t in texts:
            vec = [0.0] * 1024
            for tok in re.findall(r"[a-zA-Z0-9]+|[\u4e00-\u9fff]", t):
                h = int(hashlib.md5(tok.encode("utf-8")).hexdigest(), 16) % 1024
                vec[h] += 1.0
            vectors.append(vec)
        return vectors


# ---- 语义检索 ----
def test_semantic_search(client, sync_engine, monkeypatch):
    from app.core.db import session_scope
    from app.models.note import Note
    from app.services import embedding as emb_service
    from sqlalchemy import delete

    monkeypatch.setattr(emb_service, "EmbeddingClient", FakeEmbedding)

    async def _seed():
        async with session_scope() as session:
            await session.execute(delete(Note).where(Note.title.like("向量测试%")))
            n1 = Note(title="向量测试-知识管理", content="知识管理的四个环节")
            n2 = Note(title="向量测试-量子力学", content="量子力学的基本原理")
            session.add_all([n1, n2])
            await session.commit()
            return n1.id, n2.id

    n1_id, n2_id = asyncio.run(_seed())

    async def _index():
        async with session_scope() as session:
            note1 = (await session.execute(select(Note).where(Note.id == n1_id))).scalar_one()
            note2 = (await session.execute(select(Note).where(Note.id == n2_id))).scalar_one()
            r1 = await emb_service.index_note(session, note1.id, note1.title, note1.content)
            r2 = await emb_service.index_note(session, note2.id, note2.title, note2.content)
            await session.commit()
            return r1, r2

    r1, r2 = asyncio.run(_index())
    assert r1 >= 1 and r2 >= 1

    async def _search():
        async with session_scope() as session:
            return await emb_service.semantic_search(session, "知识管理方法", k=2)

    hits = asyncio.run(_search())
    assert len(hits) == 2
    assert hits[0]["note_id"] == n1_id, "同主题笔记应排在最前"

    async def _cleanup():
        async with session_scope() as session:
            await session.execute(delete(Note).where(Note.id.in_([n1_id, n2_id])))
            await session.commit()

    asyncio.run(_cleanup())


# ---- RAG 问答端点 ----
async def _fake_chat(self, system: str, user: str, json_mode: bool = False):  # noqa: ANN001
    return "基于片段的回答"


def test_ask_endpoint(client, monkeypatch):
    from app.api import search as search_api
    from app.core.db import session_scope
    from app.models.note import Note
    from app.services import embedding as emb_service
    from sqlalchemy import delete

    monkeypatch.setattr(emb_service, "EmbeddingClient", FakeEmbedding)
    monkeypatch.setattr(search_api.LLMClient, "chat", _fake_chat)

    async def _seed_and_index():
        async with session_scope() as session:
            await session.execute(delete(Note).where(Note.title == "RAG问答测试"))
            note = Note(title="RAG问答测试", content="知识管理能够提升个人效能")
            session.add(note)
            await session.commit()
            note_id = note.id
        async with session_scope() as session:
            note = (await session.execute(select(Note).where(Note.id == note_id))).scalar_one()
            await emb_service.index_note(session, note.id, note.title, note.content)
            await session.commit()
            return note_id

    note_id = asyncio.run(_seed_and_index())

    resp = client.post("/api/search/ask", json={"question": "知识管理"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["answer"] == "基于片段的回答"
    assert any(s["note_id"] == note_id for s in data["sources"])

    async def _cleanup():
        async with session_scope() as session:
            await session.execute(delete(Note).where(Note.id == note_id))
            await session.commit()

    asyncio.run(_cleanup())


# ---- 艾宾浩斯复习联动 ----
def test_review_lifecycle(client):
    from app.core.db import session_scope
    from app.models.note import KnowledgePoint, Note
    from app.models.smart import ReviewItem

    async def _seed():
        async with session_scope() as session:
            note = Note(title="复习联动测试", content="c", status="published")
            session.add(note)
            await session.flush()
            kp = KnowledgePoint(note_id=note.id, title="复习要点A", level=1)
            session.add(kp)
            await session.commit()
            return note.id, kp.id

    note_id, kp_id = asyncio.run(_seed())

    async def _ensure():
        async with session_scope() as session:
            note = (await session.execute(select(Note).where(Note.id == note_id))).scalar_one()
            return await ensure_for_note(session, note)

    created = asyncio.run(_ensure())
    assert created == 1
    # 幂等
    assert asyncio.run(_ensure()) == 0

    # 首个复习按设计在「次日」到期；人为改为今天以触发 due 流程
    async def _make_due_today():
        async with session_scope() as session:
            item = (
                await session.execute(select(ReviewItem).where(ReviewItem.note_id == note_id))
            ).scalar_one()
            item.due_date = date.today()
            await session.commit()

    asyncio.run(_make_due_today())

    # due 接口 → 自动生成 review 待办
    resp = client.get("/api/reviews/due")
    assert resp.status_code == 200
    due = [x for x in resp.json() if x["note_id"] == note_id]
    assert len(due) == 1
    assert due[0]["todo_id"]

    # 答对 → 阶段推进到 1（下次 +2 天）
    resp = client.post(f"/api/reviews/{due[0]['id']}/answer", json={"result": "pass"})
    data = resp.json()
    assert data["interval_stage"] == 1
    assert data["status"] == "active"

    # 人为把复习项改为到期 → 再次出现
    async def _force_due():
        async with session_scope() as session:
            item = (await session.execute(select(ReviewItem).where(ReviewItem.id == due[0]["id"]))).scalar_one()
            item.due_date = date.today() - timedelta(days=1)
            await session.commit()

    asyncio.run(_force_due())
    resp = client.get("/api/reviews/due")
    again = [x for x in resp.json() if x["id"] == due[0]["id"]]
    assert len(again) == 1
    assert again[0]["interval_stage"] == 1

    # 答错 → 重置回阶段 0
    resp = client.post(f"/api/reviews/{due[0]['id']}/answer", json={"result": "fail"})
    data = resp.json()
    assert data["interval_stage"] == 0
    # 关联 review 待办全部完成
    resp = client.get("/api/todos", params={"limit": 100})
    todos = [t for t in resp.json() if t["source"] == "review"]
    assert todos and all(t["status"] == "done" for t in todos)

    async def _cleanup():
        async with session_scope() as session:
            note = (await session.execute(select(Note).where(Note.id == note_id))).scalar_one()
            await session.delete(note)
            await session.commit()

    asyncio.run(_cleanup())


# ---- 闪卡 / 翻译 / 思维导图 ----
async def _fake_invoke_cards(self, input_data: dict, **kwargs):  # noqa: ANN001
    return {
        "cards": [
            {"front": "什么是知识管理", "back": "个人效能方法论"},
            {"front": "复习间隔", "back": "1/2/4/7/15 天"},
        ]
    }


def test_flashcards_generate_and_list(client, monkeypatch):
    from app.core.db import session_scope
    from app.models.note import Note
    from sqlalchemy import delete

    monkeypatch.setattr("app.api.notes.FlashcardPlugin.invoke", _fake_invoke_cards, raising=True)

    async def _seed():
        async with session_scope() as session:
            note = Note(title="闪卡测试", content="知识管理四环节")
            session.add(note)
            await session.commit()
            return note.id

    note_id = asyncio.run(_seed())
    resp = client.post(f"/api/notes/{note_id}/flashcards")
    assert resp.status_code == 200
    cards = resp.json()
    assert len(cards) == 2 and cards[0]["front"].startswith("什么是")
    resp = client.get(f"/api/notes/{note_id}/flashcards")
    assert len(resp.json()) == 2

    # 思维导图（无知识点 → 空树但 markdown 有标题）
    resp = client.get(f"/api/notes/{note_id}/mindmap")
    assert resp.status_code == 200
    assert resp.json()["markdown"].startswith("# 闪卡测试")

    async def _cleanup():
        async with session_scope() as session:
            await session.execute(delete(Note).where(Note.id == note_id))
            await session.commit()

    asyncio.run(_cleanup())


async def _fake_translate(self, input_data: dict, **kwargs):  # noqa: ANN001
    assert input_data["target_lang"] == "英文"
    return {"translation": "Knowledge management is important."}


def test_translate_endpoint(client, monkeypatch):
    from app.core.db import session_scope
    from app.models.note import Note
    from sqlalchemy import delete

    monkeypatch.setattr("app.api.notes.TranslatePlugin.invoke", _fake_translate, raising=True)

    async def _seed():
        async with session_scope() as session:
            note = Note(title="翻译测试", content="知识管理很重要。")
            session.add(note)
            await session.commit()
            return note.id

    note_id = asyncio.run(_seed())
    resp = client.post(f"/api/notes/{note_id}/translate", json={"target_lang": "英文"})
    assert resp.status_code == 200
    assert "Knowledge management" in resp.json()["translation"]

    async def _cleanup():
        async with session_scope() as session:
            await session.execute(delete(Note).where(Note.id == note_id))
            await session.commit()

    asyncio.run(_cleanup())


def test_mindmap_from_knowledge_points(client):
    from app.core.db import session_scope
    from app.models.note import KnowledgePoint, Note
    from sqlalchemy import delete

    async def _seed():
        async with session_scope() as session:
            await session.execute(delete(Note).where(Note.title == "导图笔记"))
            note = Note(title="导图笔记", content="c")
            session.add(note)
            await session.flush()
            kp1 = KnowledgePoint(note_id=note.id, title="一级A", level=1, sort_order=0)
            kp2 = KnowledgePoint(note_id=note.id, title="二级A1", level=2, sort_order=1)
            session.add_all([kp1, kp2])
            await session.commit()
            return note.id

    note_id = asyncio.run(_seed())
    resp = client.get(f"/api/notes/{note_id}/mindmap")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["tree"]) == 1
    assert data["tree"][0]["title"] == "一级A"
    assert data["tree"][0]["children"][0]["title"] == "二级A1"
    assert "- 一级A" in data["markdown"]

    async def _cleanup():
        async with session_scope() as session:
            await session.execute(delete(Note).where(Note.id == note_id))
            await session.commit()

    asyncio.run(_cleanup())
