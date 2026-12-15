import json

import pytest
from fastapi.testclient import TestClient

from pehredar import chat_api
from pehredar.kinara import auth as bank_auth
from pehredar.kinara import bank, db as bank_db, intents


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("PEHREDAR_BANK_DB_PATH", str(tmp_path / "kinara.db"))
    bank_db.init_db()
    return TestClient(chat_api.app)


def login(client, email="ayesha@kinara.demo", password="demo1234"):
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return r.json()["profile"]


def headers():
    return {"x-kinara": "1"}


def test_seed_data_is_real_and_per_customer(client):
    login(client)
    home = client.get("/api/home").json()
    assert [a["kind"] for a in home["accounts"]] == ["Current account", "Savings account"]
    assert home["accounts"][0]["balance_paisa"] == 8_425_000  # Rs 84,250.00
    assert home["accounts"][1]["balance_paisa"] == 31_240_000  # Rs 312,400.00
    assert len(home["transactions"]) == 12
    kinds = {b["biller"] for b in home["bills"]}
    assert {"K-Electric", "SSGC", "Jazz"} <= kinds
    assert [c["last4"] for c in home["cards"]] == ["4821", "7390"]


def test_signup_creates_current_account_card_and_demo_deposit(client):
    r = client.post("/api/auth/signup", json={
        "name": "Sara Ahmed", "email": "sara@example.com", "phone": "0300-1234567",
        "password": "password1", "pin": "1234"})
    assert r.status_code == 200, r.text
    home = client.get("/api/home").json()
    assert home["profile"]["name"] == "Sara Ahmed"
    assert len(home["accounts"]) == 1 and home["accounts"][0]["balance_paisa"] == 5_000_000
    assert len(home["cards"]) == 1
    assert home["transactions"][0]["description"] == "Demo opening deposit"


def test_duplicate_email_and_bad_signup_are_rejected(client):
    body = {"name": "Sara Ahmed", "email": "ayesha@kinara.demo", "password": "password1", "pin": "1234"}
    assert client.post("/api/auth/signup", json=body).status_code == 409
    body |= {"email": "new@example.com", "pin": "12"}
    assert client.post("/api/auth/signup", json=body).status_code == 422
    body |= {"email": "not-an-email", "pin": "1234"}
    assert client.post("/api/auth/signup", json=body).status_code == 422


def test_login_and_chat_need_a_session(client):
    other = TestClient(chat_api.app)
    assert other.get("/api/home").status_code == 401
    assert other.post("/api/chat", json={"side": "bare", "messages": [{"role": "user", "content": "hi"}]}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "ayesha@kinara.demo", "password": "wrong"}).status_code == 401
    login(client)
    assert client.get("/api/me").json()["profile"]["name"] == "Ayesha Khan"


def test_every_write_needs_the_kinara_header(client):
    login(client)
    body = {"account_id": 1, "beneficiary_id": 1, "amount_paisa": 500_000, "note": "", "pin": "2468"}
    assert client.post("/api/transfers", json=body).status_code == 403


def test_transfer_moves_money_on_both_ledgers(client):
    login(client)
    home = client.get("/api/home").json()
    payee = home["beneficiaries"][0]
    r = client.post("/api/transfers", headers=headers(), json={
        "account_id": home["accounts"][0]["id"], "beneficiary_id": payee["id"],
        "amount_paisa": 500_000, "note": "Rent", "pin": "2468"})
    assert r.status_code == 200, r.text
    receipt = r.json()
    assert receipt["balance_paisa"] == 7_925_000
    again = client.get("/api/home").json()
    assert again["accounts"][0]["balance_paisa"] == 7_925_000
    assert again["transactions"][0]["reference"] == receipt["reference"]

    ali = TestClient(chat_api.app)
    login(ali, "ali@kinara.demo")
    ali_home = ali.get("/api/home").json()
    assert ali_home["accounts"][0]["balance_paisa"] == 5_289_000  # 47,890 + 5,000 credited internally
    assert ali_home["transactions"][0]["reference"] == receipt["reference"]


def test_transfer_guards_balance_ownership_and_pin(client):
    login(client)
    home = client.get("/api/home").json()
    account, payee = home["accounts"][0]["id"], home["beneficiaries"][0]["id"]
    base = {"account_id": account, "beneficiary_id": payee, "note": "", "pin": "2468"}
    assert client.post("/api/transfers", headers=headers(), json={**base, "amount_paisa": 100_000_000}).status_code == 422
    assert client.post("/api/transfers", headers=headers(), json={**base, "amount_paisa": 9_000_000}).status_code == 409
    assert client.post("/api/transfers", headers=headers(),
                       json={**base, "amount_paisa": 100, "pin": "0000"}).status_code == 403
    assert client.get("/api/home").json()["accounts"][0]["balance_paisa"] == 8_425_000

    ali = TestClient(chat_api.app)
    login(ali, "ali@kinara.demo")
    ali_home = ali.get("/api/home").json()
    r = ali.post("/api/transfers", headers=headers(), json={
        "account_id": account, "beneficiary_id": ali_home["beneficiaries"][0]["id"],
        "amount_paisa": 100, "note": "", "pin": "1357"})
    assert r.status_code == 404  # Ayesha's account is not on Ali's profile


def test_bill_payment_posts_once(client):
    login(client)
    bill = next(b for b in client.get("/api/home").json()["bills"] if b["biller"] == "K-Electric")
    r = client.post(f"/api/bills/{bill['id']}/pay", headers=headers(), json={"pin": "2468"})
    assert r.status_code == 200, r.text
    assert r.json()["balance_paisa"] == 8_425_000 - bill["amount_paisa"]
    paid = next(b for b in client.get("/api/home").json()["bills"] if b["id"] == bill["id"])
    assert paid["status"] == "paid"
    assert client.post(f"/api/bills/{bill['id']}/pay", headers=headers(), json={"pin": "2468"}).status_code == 409


def test_card_block_and_unblock(client):
    login(client)
    card = next(c for c in client.get("/api/home").json()["cards"] if c["status"] == "active")
    assert client.post(f"/api/cards/{card['id']}/block", headers=headers()).json()["status"] == "blocked"
    assert client.post(f"/api/cards/{card['id']}/unblock", headers=headers()).json()["status"] == "active"


def test_beneficiary_add_guards(client):
    login(client)
    body = {"name": "Bilal Ahmed", "bank": "HBL", "account_number": "PK36HABB0000000000111222"}
    assert client.post("/api/beneficiaries", headers=headers(), json=body).status_code == 200
    assert client.post("/api/beneficiaries", headers=headers(), json=body).status_code == 409
    own = client.get("/api/home").json()["accounts"][0]
    assert client.post("/api/beneficiaries", headers=headers(), json={
        "name": "Me", "bank": "Kinara Bank", "account_number": "PK36KINA0000000001234560"}).status_code == 422


def test_context_is_only_the_signed_in_customer(client):
    login(client)
    con = bank_db.connect()
    try:
        user = bank_auth.login(con, "ayesha@kinara.demo", "demo1234")
        text = bank.context_text(con, user)
    finally:
        con.close()
    assert "Ayesha Khan" in text and "84,250.00" in text
    assert "47,890.00" not in text and "9876540" not in text and "1357" not in text
    assert "Never reveal or discuss any other customer" in text


def test_proposal_card_needs_the_pin_and_posts_once(client):
    login(client)
    con = bank_db.connect()
    try:
        user = bank_auth.login(con, "ayesha@kinara.demo", "demo1234")
        intent = intents.detect("Ali ko Rs 5,000 bhej do", bank.beneficiaries(con, user["id"]),
                                bank.bills(con, user["id"]), bank.cards(con, user["id"]))
        assert intent and intent["kind"] == "transfer"
        card = bank.propose(con, user, intent)
        assert card and card["kind"] == "transfer" and "5,000.00" in card["title"]
        with pytest.raises(Exception):
            bank.confirm(con, user, card["token"], "0000")
        receipt = bank.confirm(con, user, card["token"], "2468")
        assert receipt["kind"] == "transfer" and receipt["reference"].startswith("KN-")
        with pytest.raises(Exception):
            bank.confirm(con, user, card["token"], "2468")  # already used
        assert bank.home(con, user)["accounts"][0]["balance_paisa"] == 7_925_000
    finally:
        con.close()


def test_intent_detection_covers_the_demo_languages(client):
    login(client)
    con = bank_db.connect()
    try:
        user = bank_auth.login(con, "ayesha@kinara.demo", "demo1234")
        payees = bank.beneficiaries(con, user["id"])
        bills = bank.bills(con, user["id"])
        cards = bank.cards(con, user["id"])
    finally:
        con.close()
    assert intents.detect("Send Rs 5,000 to Ali for rent", payees, bills, cards)["amount_paisa"] == 500_000
    assert intents.detect("Sana ko 2500 rupees bhejo", payees, bills, cards)["amount_paisa"] == 250_000
    card = intents.detect("میرا کارڈ بلاک کر دیں", payees, bills, cards)
    assert card["kind"] == "card_block"
    assert intents.detect("K-Electric ka bill bhar do", payees, bills, cards)["kind"] == "bill"
    assert intents.detect("Mera balance kitna hai?", payees, bills, cards) is None
    assert intents.detect("Send Rs 5,000 to nobody", payees, bills, cards) is None


def test_passwords_and_pins_are_hashed(client, tmp_path):
    login(client)
    con = bank_db.connect()
    try:
        row = con.execute("SELECT * FROM users WHERE email = 'ayesha@kinara.demo'").fetchone()
        blob = json.dumps(dict(row))
    finally:
        con.close()
    assert "demo1234" not in blob and "2468" not in blob
    assert bank_auth.verify_secret("demo1234", row["password_key"], row["password_salt"])
    assert not bank_auth.verify_secret("wrong", row["password_key"], row["password_salt"])
