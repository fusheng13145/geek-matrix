"""待办清单 API 测试。"""

from datetime import datetime, timedelta


def test_todo_crud(client):
    # 创建
    resp = client.post("/api/todos", json={"title": "复习 Python 异步编程", "priority": "high"})
    assert resp.status_code == 200
    todo = resp.json()
    assert todo["status"] == "pending"
    todo_id = todo["id"]

    # 列表
    resp = client.get("/api/todos")
    assert any(t["id"] == todo_id for t in resp.json())

    # 更新状态
    resp = client.patch(f"/api/todos/{todo_id}", json={"status": "done"})
    assert resp.json()["status"] == "done"
    assert resp.json()["completed_at"] is not None

    # 删除
    resp = client.delete(f"/api/todos/{todo_id}")
    assert resp.status_code == 200
    resp = client.get("/api/todos")
    assert all(t["id"] != todo_id for t in resp.json())


def test_today_todos(client):
    # 今天到期（1 小时后）应出现在今日待办
    soon = (datetime.now() + timedelta(hours=1)).isoformat()
    client.post("/api/todos", json={"title": "今日任务", "due_at": soon})
    resp = client.get("/api/todos/today")
    assert any(t["title"] == "今日任务" for t in resp.json())

    # 明天到期的不应出现
    tomorrow = (datetime.now() + timedelta(days=1)).isoformat()
    client.post("/api/todos", json={"title": "明日任务", "due_at": tomorrow})
    resp = client.get("/api/todos/today")
    assert all(t["title"] != "明日任务" for t in resp.json())
