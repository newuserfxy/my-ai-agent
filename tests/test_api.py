from fastapi.testclient import TestClient

import server


def test_health():
    client = TestClient(server.app)
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_ask_requires_key(monkeypatch):
    monkeypatch.setattr(server, "SERVER_TOKEN", "test-token")
    client = TestClient(server.app)
    r = client.post("/ask", json={"message": "hi"})
    assert r.status_code == 401


def test_ask_with_key(monkeypatch):
    # 用假的 route / run_specialist 应付，绝不真调大模型
    monkeypatch.setattr(server, "SERVER_TOKEN", "test-token")
    monkeypatch.setattr(server, "RATE_LIMIT", 100)
    monkeypatch.setattr(server, "route", lambda q: "docs")
    monkeypatch.setattr(server, "run_specialist", lambda key, q, **kw: "这是测试回答")

    client = TestClient(server.app)
    r = client.post(
        "/ask",
        json={"message": "年假有几天？"},
        headers={"x-api-key": "test-token"},
    )
    assert r.status_code == 200
    data = r.json()
    assert data["agent"] == "docs"
    assert data["reply"] == "这是测试回答"


def test_rate_limit(monkeypatch):
    monkeypatch.setattr(server, "SERVER_TOKEN", "token-rate-test")
    monkeypatch.setattr(server, "RATE_LIMIT", 2)         # 临时把上限改成 2
    monkeypatch.setattr(server, "route", lambda q: "general")
    monkeypatch.setattr(server, "run_specialist", lambda key, q, **kw: "ok")
    server._hits.clear()                                  # 清掉之前测试留下的计数

    client = TestClient(server.app)
    h = {"x-api-key": "token-rate-test"}
    codes = [
        client.post("/ask", json={"message": "hi"}, headers=h).status_code
        for _ in range(3)
    ]
    assert codes[:2] == [200, 200]
    assert codes[2] == 429

def test_stats(monkeypatch):
    monkeypatch.setattr(server, "SERVER_TOKEN", "test-token")
    client = TestClient(server.app)
    r = client.get("/stats", headers={"x-api-key": "test-token"})
    assert r.status_code == 200
    d = r.json()
    for k in ("uptime_seconds", "requests", "errors", "by_path"):
        assert k in d
