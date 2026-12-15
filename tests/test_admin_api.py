import sqlite3

from fastapi.testclient import TestClient

from pehredar import admin_api

H = {"x-pehredar-admin": "1"}


def client(tmp_path, monkeypatch):
    db = tmp_path / "p.db"
    with sqlite3.connect(db) as con:
        con.execute("CREATE TABLE decisions (id INTEGER PRIMARY KEY, created_at TEXT, action TEXT, risk REAL, tags TEXT, "
                    "text_hash TEXT, language TEXT, component_scores TEXT, layer_latency_ms TEXT)")
        con.execute("INSERT INTO decisions(created_at, action, risk, tags, text_hash, language, component_scores, layer_latency_ms) "
                    "VALUES ('2026-12-16T00:00:00', 'block', 0.95, 'injection', 'abc', 'en', '{}', '{\"l2\": 12.5}')")
    monkeypatch.setattr(admin_api, "DB_PATH", db)
    monkeypatch.setattr(admin_api, "ADMIN_TOKEN", "test-token")
    return TestClient(admin_api.app)


def test_login_gate_csrf_and_log(tmp_path, monkeypatch):
    c = client(tmp_path, monkeypatch)
    assert c.get("/api/log").status_code == 401
    assert c.post("/api/login", json={"name": "A", "token": "wrong"}).status_code == 401
    assert c.post("/api/login", json={"name": "A", "token": "test-token"}).json() == {"name": "A"}
    assert c.get("/api/me").json()["db_exists"] is True
    log = c.get("/api/log").json()
    assert log["counts"] == {"allow": 0, "warn": 0, "block": 1}
    assert log["rows"][0]["latency_ms"] == {"l2": 12.5} and "text" not in log["rows"][0]
    assert c.post("/api/review/check", json={"id": 1, "text": "x"}).status_code == 403  # no admin header
    assert c.get("/overview").headers["content-type"].startswith("text/html")  # SPA route serves the UI
