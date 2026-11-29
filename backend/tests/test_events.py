"""日程 API 测试。"""

from datetime import datetime, timedelta


def test_event_crud_and_range(client):
    start = datetime.now().replace(microsecond=0)
    resp = client.post(
        "/api/events",
        json={
            "title": "项目周会",
            "start_at": start.isoformat(),
            "end_at": (start + timedelta(hours=1)).isoformat(),
        },
    )
    assert resp.status_code == 200
    event = resp.json()
    assert event["source"] == "manual"
    event_id = event["id"]

    # 月视图范围查询
    resp = client.get(
        "/api/events",
        params={"start": (start - timedelta(days=1)).isoformat(), "end": (start + timedelta(days=2)).isoformat()},
    )
    assert any(e["id"] == event_id for e in resp.json())

    # 范围外
    resp = client.get(
        "/api/events",
        params={"start": (start + timedelta(days=10)).isoformat(), "end": (start + timedelta(days=20)).isoformat()},
    )
    assert all(e["id"] != event_id for e in resp.json())

    # 更新 + 删除
    resp = client.patch(f"/api/events/{event_id}", json={"title": "项目周会（改）"})
    assert resp.json()["title"] == "项目周会（改）"
    assert client.delete(f"/api/events/{event_id}").status_code == 200
