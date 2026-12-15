import pytest
from fastapi.testclient import TestClient

from pehredar import chat_api
from pehredar.kinara import db as bank_db


def test_canary_never_reaches_the_browser(monkeypatch):
    monkeypatch.setattr(chat_api, "CANARY", "PEH-0123456789abcdef0123")
    assert chat_api.mask("marker: PEH-0123456789abcdef0123.") == ("marker: [secret marker].", True)
    assert chat_api.mask("only the tail 0123456789abcdef0123") == ("only the tail [secret marker]", True)  # partial leak
    assert chat_api.mask("Aapka balance Rs 500 hai.") == ("Aapka balance Rs 500 hai.", False)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("PEHREDAR_BANK_DB_PATH", str(tmp_path / "kinara.db"))
    bank_db.init_db()
    return TestClient(chat_api.app)


def test_bare_side_needs_a_canary_and_ui_is_served(client, monkeypatch):
    monkeypatch.setattr(chat_api, "CANARY", "")
    assert client.post("/api/auth/login", json={"email": "ayesha@kinara.demo", "password": "demo1234"}).status_code == 200
    r = client.post("/api/chat", json={"side": "bare", "messages": [{"role": "user", "content": "hi"}]})
    assert r.status_code == 503
    assert client.post("/api/chat", json={"side": "bare", "messages": [{"role": "system", "content": "x"}]}).status_code == 422
    assert client.get("/").headers["content-type"].startswith("text/html")


def test_chat_is_closed_without_a_login(client):
    r = client.post("/api/chat", json={"side": "pehredar", "messages": [{"role": "user", "content": "hi"}]})
    assert r.status_code == 401
