"""设置 API 测试：插件配置种子、热更新、系统状态。"""


def test_settings_list_has_seeds(client):
    resp = client.get("/api/settings")
    assert resp.status_code == 200
    ids = {p["plugin_id"] for p in resp.json()}
    assert "source.local_video" in ids
    assert "ai.llm" in ids
    assert "ai.asr" in ids
    assert "ai.knowledge_extract" in ids


def test_settings_update_takes_effect(client):
    resp = client.get("/api/settings")
    llm = next(p for p in resp.json() if p["plugin_id"] == "ai.llm")
    original_model = llm["config"].get("model")

    resp = client.put(
        "/api/settings/ai.llm",
        json={"config": {"model": "qwen2.5:14b-instruct"}},
    )
    assert resp.status_code == 200
    assert resp.json()["config"]["model"] == "qwen2.5:14b-instruct"

    # 热更新后注册中心立即生效
    resp = client.get("/api/settings")
    llm = next(p for p in resp.json() if p["plugin_id"] == "ai.llm")
    assert llm["config"]["model"] == "qwen2.5:14b-instruct"

    # 启停切换
    resp = client.put("/api/settings/ai.llm", json={"enabled": False})
    assert resp.json()["enabled"] is False

    # 恢复原值
    client.put("/api/settings/ai.llm", json={"config": {"model": original_model}, "enabled": True})


def test_system_status(client):
    resp = client.get("/api/settings/system")
    assert resp.status_code == 200
    data = resp.json()
    assert "llm_model" in data and "storage_dir" in data
