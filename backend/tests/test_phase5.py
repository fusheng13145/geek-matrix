"""阶段五测试：认证隔离、知识图谱、ICS、Bark 推送、WebDAV 备份、播客匹配。"""

import io
import zipfile

from app.core.config import get_settings
from app.plugins.sources.podcast import PodcastSourcePlugin
from app.plugins.sources.rss import AudioUrlRe


def test_podcast_and_audio_url_matching():
    plugin = PodcastSourcePlugin()
    assert plugin.match("https://media.example.com/ep/42/episode.mp3?token=x")
    assert plugin.match("https://cdn.example.com/show/ep1.m4a")
    assert not plugin.match("https://blog.example.com/post/123")
    assert AudioUrlRe.match("https://x.com/a.MP3")
    assert not AudioUrlRe.match("https://x.com/page.html")


def test_auth_register_login_isolation(client, monkeypatch):
    # 开启多用户模式
    monkeypatch.setattr(get_settings(), "auth_enabled", True)

    # 注册 → 拿 token
    resp = client.post(
        "/api/auth/register",
        json={"username": "alice", "password": "secret123", "display_name": "爱丽丝"},
    )
    assert resp.status_code == 200
    token = resp.json()["access_token"]
    assert resp.json()["username"] == "alice"

    # 带令牌创建待办 → 归属 alice
    headers = {"Authorization": f"Bearer {token}"}
    resp = client.post("/api/todos", json={"title": "alice 的待办"}, headers=headers)
    assert resp.status_code == 200

    # 不带令牌（默认用户）：读被拒 401
    resp = client.get("/api/todos")
    assert resp.status_code == 401

    # 带令牌可见
    resp = client.get("/api/todos", headers=headers)
    assert any(t["title"] == "alice 的待办" for t in resp.json())

    # 无令牌的写操作被拒绝
    resp = client.post("/api/todos", json={"title": "匿名写入"})
    assert resp.status_code == 401

    # 登录错误密码 → 401
    resp = client.post("/api/auth/login", json={"username": "alice", "password": "wrong"})
    assert resp.status_code == 401
    resp = client.post("/api/auth/login", json={"username": "alice", "password": "secret123"})
    assert resp.status_code == 200

    # me 端点
    resp = client.get("/api/auth/me", headers=headers)
    assert resp.json()["username"] == "alice"


def test_auth_disabled_default(client):
    resp = client.get("/api/auth/status")
    assert resp.json()["auth_enabled"] is False
    resp = client.get("/api/auth/me")
    assert resp.json()["id"] == "00000000-0000-0000-0000-000000000001"


def test_graph_nodes_and_edges(client):
    # 两篇笔记共享一个标签
    n1 = client.post("/api/notes", json={"title": "图谱-知识管理", "tags": ["图谱测试"]}).json()
    n2 = client.post("/api/notes", json={"title": "图谱-学习方法", "tags": ["图谱测试"]}).json()

    resp = client.get("/api/graph")
    assert resp.status_code == 200
    data = resp.json()
    node_ids = {n["id"] for n in data["nodes"]}
    tag_node = f"tag:图谱测试"
    assert tag_node in node_ids and n1["id"] in node_ids and n2["id"] in node_ids
    assert sum(1 for e in data["edges"] if e["target"] == tag_node) >= 2
    tag = next(n for n in data["nodes"] if n["id"] == tag_node)
    assert tag["size"] >= 2

    client.delete(f"/api/notes/{n1['id']}")
    client.delete(f"/api/notes/{n2['id']}")


def test_ics_export(client):
    import datetime as dt

    resp = client.post(
        "/api/events",
        json={
            "title": "ICS 测试日程",
            "start_at": dt.datetime(2026, 12, 5, 14, 0).isoformat(),
            "end_at": dt.datetime(2026, 12, 5, 15, 0).isoformat(),
        },
    )
    event_id = resp.json()["id"]
    resp = client.get("/api/events/export.ics")
    assert resp.status_code == 200
    body = resp.content.decode("utf-8")
    assert body.startswith("BEGIN:VCALENDAR")
    assert "ICS 测试日程" in body
    assert f"UID:{event_id}@geek-matrix" in body
    assert "DTSTART:20261205T140000" in body
    client.delete(f"/api/events/{event_id}")


class _FakeResp:
    def __init__(self, status_code=200):
        self.status_code = status_code

    def raise_for_status(self):
        return None


class _FakeAsyncClient:
    calls: list[tuple[str, str]] = []
    payloads: dict[str, bytes] = {}

    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def get(self, url, **kwargs):
        _FakeAsyncClient.calls.append(("GET", url))
        return _FakeResp(200)

    async def request(self, method, url, **kwargs):
        _FakeAsyncClient.calls.append((method, url))
        return _FakeResp(201 if method == "MKCOL" else 405)

    async def put(self, url, content=None, **kwargs):
        _FakeAsyncClient.calls.append(("PUT", url))
        _FakeAsyncClient.payloads[url] = content or b""
        return _FakeResp(201)


def test_bark_push_plugin(client, monkeypatch):
    import app.plugins.tools.bark as bark_mod

    # 配置 device_key（热更新）
    client.put("/api/settings/tool.bark", json={"config": {"device_key": "testkey123"}})

    async def _fake_run_capture():
        plugin = bark_mod.BarkPushPlugin()
        return await plugin.run({"title": "解析完成", "body": "测试"})

    import asyncio

    monkeypatch.setattr(bark_mod.httpx, "AsyncClient", _FakeAsyncClient)
    result = asyncio.run(_fake_run_capture())
    assert result["ok"] is True
    gets = [u for m, u in _FakeAsyncClient.calls if m == "GET"]
    assert any("testkey123" in u and "%E8%A7%A3%E6%9E%90" in u for u in gets), "推送 URL 应包含 key 与转义中文"


def test_webdav_backup(client, monkeypatch):
    # 准备一篇笔记 + 配置 WebDAV
    note = client.post("/api/notes", json={"title": "备份测试笔记", "content": "内容"}).json()
    client.put("/api/settings/tool.webdav", json={"config": {"url": "https://dav.example.com/dav"}})

    import asyncio

    import app.api.sync as sync_mod

    monkeypatch.setattr(sync_mod.httpx, "AsyncClient", _FakeAsyncClient)
    _FakeAsyncClient.calls.clear()
    resp = client.post("/api/sync/backup")
    assert resp.status_code == 200
    data = resp.json()
    assert data["notes"] >= 1
    assert any("notes-backup-" in f for f in data["uploaded"])
    puts = [u for m, u in _FakeAsyncClient.calls if m == "PUT"]
    assert any(u.endswith("geek-matrix.ics") for u in puts)
    # zip 内容可读（取 notes-backup 负载）
    zip_url = next(u for u in puts if "notes-backup-" in u)
    zf = zipfile.ZipFile(io.BytesIO(_FakeAsyncClient.payloads[zip_url]))
    assert any(n.endswith(".md") for n in zf.namelist())

    client.delete(f"/api/notes/{note['id']}")


def test_webdav_backup_requires_config(client):
    # 显式清空配置（防止其他用例的设置残留）
    client.put("/api/settings/tool.webdav", json={"config": {"url": ""}})
    resp = client.post("/api/sync/backup")
    assert resp.status_code == 400
    assert "未配置 WebDAV" in resp.json()["detail"]
