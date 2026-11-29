"""阶段十测试：循环任务自动续期。"""


def test_recurring_todo_renews_on_complete(client):
    from datetime import datetime, timedelta

    todo = client.post(
        "/api/todos",
        json={
            "title": "每日站会",
            "repeat": "daily",
            "due_at": (datetime.now() + timedelta(days=1)).isoformat(),
        },
    ).json()
    todo_id = todo["id"]

    # 完成 → 生成下一期（due_at 顺延 1 天，pending）
    resp = client.patch(f"/api/todos/{todo_id}", json={"status": "done"})
    assert resp.status_code == 200

    todos = client.get("/api/todos").json()
    renewed = [t for t in todos if t["title"] == "每日站会" and t["status"] == "pending"]
    assert len(renewed) == 1, "应自动生成下一期循环待办"
    assert renewed[0]["repeat"] == "daily"
    assert renewed[0]["id"] != todo_id
    next_due = datetime.fromisoformat(renewed[0]["due_at"])
    old_due = datetime.fromisoformat(todo["due_at"])
    assert (next_due - old_due).days == 1

    # 完成项保持已完成
    done = [t for t in todos if t["id"] == todo_id]
    assert done[0]["status"] == "done"


def test_weekly_todo_renews(client):
    from datetime import datetime, timedelta

    todo = client.post(
        "/api/todos",
        json={"title": "每周复盘", "repeat": "weekly"},
    ).json()
    client.patch(f"/api/todos/{todo['id']}", json={"status": "done"})

    todos = client.get("/api/todos").json()
    renewed = [t for t in todos if t["title"] == "每周复盘" and t["status"] == "pending"]
    assert len(renewed) == 1
    assert renewed[0]["repeat"] == "weekly"

    # 无 due_at 时按完成时间顺延一周
    base = datetime.fromisoformat(renewed[0]["due_at"])
    now = datetime.now()
    delta_days = (base - now).total_seconds() / 86400
    assert 6 < delta_days <= 8


def test_non_repeating_todo_no_renewal(client):
    todo = client.post("/api/todos", json={"title": "一次性任务", "repeat": "none"}).json()
    client.patch(f"/api/todos/{todo['id']}", json={"status": "done"})
    todos = client.get("/api/todos").json()
    assert all(t["id"] != todo["id"] for t in todos if t["status"] == "pending")
