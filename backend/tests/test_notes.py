"""知识库 API 测试：CRUD、中文全文检索、标签、发布。"""

NOTE_CONTENT = """## 核心摘要
Python 的 asyncio 通过事件循环实现单线程并发，适合 IO 密集型任务。

## 知识点梳理
### 1. 事件循环 [01:23 - 03:45]
- 协程通过 await 让出控制权，事件循环负责调度
"""


def test_note_crud_and_search(client):
    # 创建带标签的笔记
    resp = client.post(
        "/api/notes",
        json={"title": "Python 异步编程笔记", "content": NOTE_CONTENT, "tags": ["python", "异步编程"]},
    )
    assert resp.status_code == 200
    note = resp.json()
    assert note["status"] == "draft"
    note_id = note["id"]

    # 中文全文检索：摘要关键词
    resp = client.get("/api/notes", params={"q": "事件循环"})
    hits = resp.json()
    assert any(h["note"]["id"] == note_id for h in hits)
    hit = next(h for h in hits if h["note"]["id"] == note_id)
    assert "<mark>" in hit["snippet"]

    # 标签筛选
    resp = client.get("/api/notes", params={"tag": "python"})
    assert any(n["id"] == note_id for n in resp.json())

    # 标签列表带计数
    resp = client.get("/api/notes/tags")
    tags = {t["name"]: t["count"] for t in resp.json()}
    assert tags.get("python") == 1

    # 更新内容后检索命中新关键词
    resp = client.patch(f"/api/notes/{note_id}", json={"content": "新增内容：FastAPI 依赖注入详解"})
    assert resp.status_code == 200
    resp = client.get("/api/notes", params={"q": "依赖注入"})
    assert any(h["note"]["id"] == note_id for h in resp.json())

    # 发布
    resp = client.post(f"/api/notes/{note_id}/publish")
    assert resp.json()["status"] == "published"

    # 删除后检索不再命中
    assert client.delete(f"/api/notes/{note_id}").status_code == 200
    resp = client.get("/api/notes", params={"q": "依赖注入"})
    assert all(h["note"]["id"] != note_id for h in resp.json())


def test_search_tag_fallback(client):
    resp = client.post("/api/notes", json={"title": "机器学习入门", "content": "梯度下降算法", "tags": ["机器学习"]})
    note_id = resp.json()["id"]
    # 以「#机器学习」形式检索走标签回退
    resp = client.get("/api/notes", params={"q": "#机器学习"})
    assert any(h["note"]["id"] == note_id for h in resp.json())
    client.delete(f"/api/notes/{note_id}")


def test_knowledge_points_returned(client):
    resp = client.post("/api/notes", json={"title": "带知识点的笔记", "content": "内容"})
    note_id = resp.json()["id"]
    detail = client.get(f"/api/notes/{note_id}").json()
    assert "knowledge_points" in detail
    client.delete(f"/api/notes/{note_id}")
