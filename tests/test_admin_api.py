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


def test_log_search_language_and_pages(tmp_path, monkeypatch):
    c = client(tmp_path, monkeypatch)  # row 1: block, en, tag injection, hash abc
    with sqlite3.connect(admin_api.DB_PATH) as con:
        for i in range(2, 8):  # rows 2..7: allow, roman_ur, tag l2_attack
            con.execute("INSERT INTO decisions(created_at, action, risk, tags, text_hash, language) "
                        "VALUES ('2026-12-16T00:00:00', 'allow', 0.1, 'l2_attack', ?, 'roman_ur')", (f"f{i}",))
    c.post("/api/login", json={"name": "A", "token": "test-token"})
    page2 = c.get("/api/log?limit=3&page=2").json()
    assert page2["total"] == 7 and [r["id"] for r in page2["rows"]] == [4, 3, 2]
    assert c.get("/api/log?limit=3&page=3").json()["rows"][0]["id"] == 1
    assert c.get("/api/log?q=ABC").json()["total"] == 1                      # hash prefix, any case
    assert c.get("/api/log?q=l2_").json()["total"] == 6                      # tag, _ is literal
    assert c.get("/api/log?q=l2%").json()["total"] == 0                      # % is literal too
    assert [r["id"] for r in c.get("/api/log?q=5").json()["rows"]] == [5]   # request id
    lang = c.get("/api/log?language=roman_ur&action=block").json()
    assert lang["total"] == 0 and lang["counts"] == {"allow": 6, "warn": 0, "block": 0}  # tabs count the search
