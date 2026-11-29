"""阶段九测试：习惯打卡、全库备份、项目 Git 提交。"""

import asyncio
from datetime import date, timedelta

from sqlalchemy import select

from app.core.db import session_scope
from app.models.habit import Habit, HabitCheck


def test_habit_toggle_and_streak(client):
    created = client.post("/api/habits", json={"name": "每日阅读", "icon": "📖"}).json()
    habit_id = created["id"]

    # 今日打卡
    resp = client.post(f"/api/habits/{habit_id}/toggle")
    assert resp.status_code == 200
    data = resp.json()
    assert data["checked"] is True
    assert data["streak"] == 1

    # 昨天也打卡 → 连续 2 天
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    resp = client.post(f"/api/habits/{habit_id}/toggle", json={"date": yesterday})
    assert resp.json()["checked"] is True
    resp = client.get("/api/habits")
    me = next(h for h in resp.json() if h["id"] == habit_id)
    assert me["streak"] == 2
    assert me["today_checked"] is True

    # 再次切换今天 → 取消打卡，streak 依昨天起算为 1
    resp = client.post(f"/api/habits/{habit_id}/toggle")
    assert resp.json()["checked"] is False
    resp = client.get("/api/habits")
    me = next(h for h in resp.json() if h["id"] == habit_id)
    assert me["today_checked"] is False
    assert me["streak"] == 1

    # 删除
    client.delete(f"/api/habits/{habit_id}")
    assert all(h["id"] != habit_id for h in client.get("/api/habits").json())


def test_backup_export_and_import(client):
    note = client.post("/api/notes", json={"title": "备份集成笔记", "content": "内容", "tags": ["备份测试"]}).json()
    todo = client.post("/api/todos", json={"title": "备份集成待办"}).json()
    project = client.post("/api/projects", json={"name": "备份集成项目"}).json()
    client.patch(f"/api/todos/{todo['id']}", json={"project_id": project["id"]})

    export = client.get("/api/backup/export").json()
    assert export["version"] == 1
    assert any(n["title"] == "备份集成笔记" for n in export["notes"])
    assert any(p["name"] == "备份集成项目" for p in export["projects"])
    linked_todo = next(t for t in export["todos"] if t["title"] == "备份集成待办")
    assert linked_todo["project"] == "备份集成项目", "导出应按名称保留项目关联"

    # 导入（增量）：同名项目复用、同名笔记跳过
    resp = client.post("/api/backup/import", json={"data": export})
    assert resp.status_code == 200
    imported = resp.json()["imported"]
    assert imported["notes"] == 0, "同名笔记应跳过"
    assert imported["projects"] == 0

    # 清理
    client.delete(f"/api/notes/{note['id']}")
    client.delete(f"/api/trash/note/{note['id']}")
    client.delete(f"/api/todos/{todo['id']}")
    client.delete(f"/api/trash/todo/{todo['id']}")
    client.delete(f"/api/projects/{project['id']}")
    client.delete(f"/api/trash/project/{project['id']}")


def test_project_commits_with_local_repo(client):
    import os

    repo_root = os.getcwd()
    while not os.path.exists(os.path.join(repo_root, ".git")) and repo_root != os.path.dirname(repo_root):
        repo_root = os.path.dirname(repo_root)

    p = client.post("/api/projects", json={"name": "Git 提交测试", "local_path": repo_root}).json()
    resp = client.get(f"/api/projects/{p['id']}/commits")
    assert resp.status_code == 200
    commits = resp.json()
    assert len(commits) >= 1, "本仓库存在 .git，应能读取提交"
    assert commits[0]["hash"] and commits[0]["message"]

    # 无路径 → 空列表
    p2 = client.post("/api/projects", json={"name": "无路径项目"}).json()
    resp = client.get(f"/api/projects/{p2['id']}/commits")
    assert resp.json() == []

    for pid in (p["id"], p2["id"]):
        client.delete(f"/api/projects/{pid}")
        client.delete(f"/api/trash/project/{pid}")
