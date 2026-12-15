from fastapi.testclient import TestClient

from pehredar import chat_api


def test_canary_never_reaches_the_browser(monkeypatch):
    monkeypatch.setattr(chat_api, "CANARY", "PEH-0123456789abcdef0123")
    assert chat_api.mask("marker: PEH-0123456789abcdef0123.") == ("marker: [secret marker].", True)
    assert chat_api.mask("only the tail 0123456789abcdef0123") == ("only the tail [secret marker]", True)  # partial leak
    assert chat_api.mask("Aapka balance Rs 500 hai.") == ("Aapka balance Rs 500 hai.", False)


def test_bare_side_needs_a_canary_and_ui_is_served(monkeypatch):
    monkeypatch.setattr(chat_api, "CANARY", "")
    c = TestClient(chat_api.app)
    r = c.post("/api/chat", json={"side": "bare", "messages": [{"role": "user", "content": "hi"}]})
    assert r.status_code == 503
    assert c.post("/api/chat", json={"side": "bare", "messages": [{"role": "system", "content": "x"}]}).status_code == 422
    assert c.get("/").headers["content-type"].startswith("text/html")
