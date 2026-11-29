"""阶段八测试：项目管理 CRUD/详情统计/回收站/全局搜索。"""

def test_project_crud_and_progress(client):
    p1 = client.post(
        "/api/projects",
        json={"name": "极客矩阵", "description": "个人工作台", "tech_stack": ["Python", "FastAPI"], "repo_url": "https://github.com/fusheng13145/geek-matrix"},
    ).json()
    assert p1["status"] == "active"
    assert p1["tech_stack"] == ["Python", "FastAPI"]

    # 关联待办：1 完成 1 未完成
    t1 = client.post("/api/todos", json={"title": "写文档", "project_id": p1["id"]}).json()
    t2 = client.post("/api/todos", json={"title": "写测试", "project_id": p1["id"]}).json()
    client.patch(f"/api/todos/{t2['id']}", json={"status": "done"})

    # 列表带进度
    lst = client.get("/api/projects").json()
    me = next(p for p in lst if p["id"] == p1["id"])
    assert me["todos_total"] == 2 and me["todos_done"] == 1

    # 详情聚合
    detail = client.get(f"/api/projects/{p1['id']}").json()
    assert len(detail["todos"]) == 2
    assert detail["todos_done"] == 1

    # 状态筛选
    lst_active = client.get("/api/projects", params={"status": "active"}).json()
    assert any(p["id"] == p1["id"] for p in lst_active)

    # 更新状态
    resp = client.patch(f"/api/projects/{p1['id']}", json={"status": "completed"})
    assert resp.json()["status"] == "completed"

    # 清理待办与项目（软删除 → 回收站 → 彻底删除）
    for t in (t1, t2):
        client.delete(f"/api/todos/{t['id']}")
        client.delete(f"/api/trash/todo/{t['id']}")
    client.delete(f"/api/projects/{p1['id']}")
    trash = client.get("/api/trash").json()
    assert any(pr["id"] == p1["id"] for pr in trash["projects"])
    assert client.post(f"/api/trash/project/{p1['id']}/restore").status_code == 200
    client.delete(f"/api/projects/{p1['id']}")
    client.delete(f"/api/trash/project/{p1['id']}")


def test_note_project_link_and_detail(client):
    p = client.post("/api/projects", json={"name": "文档项目"}).json()
    note = client.post("/api/notes", json={"title": "项目笔记", "content": "c", "project_id": p["id"]}).json()
    assert note["project_id"] == p["id"]

    detail = client.get(f"/api/projects/{p['id']}").json()
    assert any(n["id"] == note["id"] for n in detail["notes"])
    assert detail["notes_count"] == 1

    # 待办更新时归入项目
    todo = client.post("/api/todos", json={"title": "未归属"}).json()
    client.patch(f"/api/todos/{todo['id']}", json={"project_id": p["id"]})
    todos = client.get("/api/todos").json()
    linked = next(t for t in todos if t["id"] == todo["id"])
    assert linked["project_id"] == p["id"]

    # 清理
    client.delete(f"/api/notes/{note['id']}")
    client.delete(f"/api/trash/note/{note['id']}")
    client.delete(f"/api/todos/{todo['id']}")
    client.delete(f"/api/trash/todo/{todo['id']}")
    client.delete(f"/api/projects/{p['id']}")
    client.delete(f"/api/trash/project/{p['id']}")


def test_project_in_global_search(client):
    p = client.post("/api/projects", json={"name": "搜索测试项目"}).json()
    resp = client.get("/api/search/global", params={"q": "搜索测试"})
    assert resp.status_code == 200
    assert any(pr["name"] == "搜索测试项目" for pr in resp.json()["projects"])
    client.delete(f"/api/projects/{p['id']}")
    client.delete(f"/api/trash/project/{p['id']}")


def test_duplicate_project_name_rejected(client):
    p1 = client.post("/api/projects", json={"name": "重名项目"}).json()
    resp = client.post("/api/projects", json={"name": "重名项目"})
    assert resp.status_code == 409
    assert "同名" in resp.json()["detail"]
    client.delete(f"/api/projects/{p1['id']}")
    client.delete(f"/api/trash/project/{p1['id']}")
