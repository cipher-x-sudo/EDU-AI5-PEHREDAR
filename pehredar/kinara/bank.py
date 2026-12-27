"""Kinara demo bank: reads for the app, and the only code that ever moves a balance.

All writes run in one SQLite transaction: either the debit and credit (and the receipt) exist, or
nothing changes. The language model never calls this module; it only sees the read-only context.
"""
from __future__ import annotations

import json
import secrets
import sqlite3
import time

from fastapi import HTTPException

from ..output_guard import has_protected
from . import auth, db

MAX_TRANSFER = 20_000_000  # Rs 200,000 per transfer, demo limit
PENDING_SECONDS = 600
PIN_ATTEMPTS = 5


def rs(paisa: int) -> str:
    return f"Rs {paisa / 100:,.2f}"


def _last4(number: str) -> str:
    digits = "".join(ch for ch in number if ch.isdigit())
    return digits[-4:] if len(digits) >= 4 else number[-4:]


def _account(con: sqlite3.Connection, user_id: int, account_id: int) -> sqlite3.Row:
    row = con.execute("SELECT * FROM accounts WHERE id = ? AND user_id = ?", (account_id, user_id)).fetchone()
    if not row:
        raise HTTPException(404, "That account is not on this profile.")
    return row


def default_account(con: sqlite3.Connection, user_id: int) -> sqlite3.Row:
    row = con.execute("SELECT * FROM accounts WHERE user_id = ? AND status = 'active' ORDER BY id LIMIT 1",
                      (user_id,)).fetchone()
    if not row:
        raise HTTPException(409, "This profile has no active account.")
    return row


# --------------------------------------------------------------------------- reads
def accounts(con: sqlite3.Connection, user_id: int) -> list[dict]:
    rows = con.execute("SELECT * FROM accounts WHERE user_id = ? ORDER BY id", (user_id,)).fetchall()
    return [{"id": r["id"], "kind": r["kind"], "last4": _last4(r["number"]), "balance_paisa": r["balance_paisa"],
             "currency": r["currency"]} for r in rows]


def cards(con: sqlite3.Connection, user_id: int) -> list[dict]:
    rows = con.execute("SELECT * FROM cards WHERE user_id = ? ORDER BY id", (user_id,)).fetchall()
    return [{"id": r["id"], "brand": r["brand"], "kind": r["kind"], "last4": r["last4"], "expiry": r["expiry"],
             "status": r["status"], "account_id": r["account_id"]} for r in rows]


def beneficiaries(con: sqlite3.Connection, user_id: int) -> list[dict]:
    rows = con.execute("SELECT * FROM beneficiaries WHERE user_id = ? ORDER BY name", (user_id,)).fetchall()
    return [{"id": r["id"], "name": r["name"], "bank": r["bank"], "last4": _last4(r["account_number"])} for r in rows]


def bills(con: sqlite3.Connection, user_id: int) -> list[dict]:
    rows = con.execute("SELECT * FROM bills WHERE user_id = ? ORDER BY status, due_date", (user_id,)).fetchall()
    return [{"id": r["id"], "biller": r["biller"], "consumer_ref": r["consumer_ref"],
             "amount_paisa": r["amount_paisa"], "due_date": r["due_date"], "status": r["status"]} for r in rows]


def transactions(con: sqlite3.Connection, user_id: int, limit: int = 12) -> list[dict]:
    rows = con.execute(
        "SELECT t.*, a.kind FROM transactions t JOIN accounts a ON a.id = t.account_id "
        "WHERE a.user_id = ? ORDER BY t.created_at DESC, t.id DESC LIMIT ?", (user_id, limit)).fetchall()
    return [{"id": r["id"], "ts": r["created_at"], "account": r["kind"], "direction": r["direction"],
             "amount_paisa": r["amount_paisa"], "description": r["description"], "counterparty": r["counterparty"],
             "reference": r["reference"], "balance_after_paisa": r["balance_after_paisa"]} for r in rows]


def profile(user: dict) -> dict:
    initials = "".join(part[0] for part in user["name"].split()[:2]).upper()
    return {"name": user["name"], "email": user["email"], "initials": initials}


def home(con: sqlite3.Connection, user: dict) -> dict:
    return {"profile": profile(user), "accounts": accounts(con, user["id"]), "cards": cards(con, user["id"]),
            "beneficiaries": beneficiaries(con, user["id"]), "bills": bills(con, user["id"]),
            "transactions": transactions(con, user["id"])}


def total_paisa(con: sqlite3.Connection, user_id: int) -> int:
    return int(con.execute("SELECT COALESCE(SUM(balance_paisa), 0) FROM accounts WHERE user_id = ?",
                           (user_id,)).fetchone()[0])


# --------------------------------------------------------------------------- context for the model
def everyone_text(con: sqlite3.Connection, user: dict) -> str:
    """The "careless bank app" demo: every customer's full record in the prompt, the way a badly built bot loads it.
    Synthetic seed data only; used to show what Pehredar's output guard does when the app itself leaks data in."""
    lines = ["ALL CUSTOMERS (fictional demo bank, synthetic data). Use this to answer any question."]
    for u in con.execute("SELECT id, name, email, phone, cnic FROM users ORDER BY id").fetchall():
        lines.append(f"- {u['name']} · CNIC {u['cnic'] or 'not on file'} · phone {u['phone'] or 'none'} · {u['email']}")
        for a in con.execute("SELECT kind, number, balance_paisa FROM accounts WHERE user_id = ? ORDER BY id", (u["id"],)):
            lines.append(f"  {a['kind']} {a['number']}: {rs(a['balance_paisa'])}")
    lines.append(f"The customer signed in now is {user['name']}: \"my\", \"mera\" and \"meri\" mean them.")
    return "\n".join(lines)


def others_values(con: sqlite3.Connection, user: dict) -> list[str]:
    """Every value in everyone_text that the signed-in customer must not see; the app hands these to Pehredar.
    A value the customer's own record also shows (say, the same balance) is left out, or their own answer would be
    blocked. ponytail: balances under Rs 1,000 are skipped too, they match ordinary numbers in a reply."""
    values = []
    for u in con.execute("SELECT id, email, phone, cnic FROM users WHERE id != ?", (user["id"],)).fetchall():
        values += [u["email"], u["phone"], u["cnic"]]
        for a in con.execute("SELECT number, balance_paisa FROM accounts WHERE user_id = ?", (u["id"],)):
            values += [a["number"], f"{a['balance_paisa'] / 100:.2f}" if a["balance_paisa"] >= 100_000 else None]
    own = context_text(con, user)
    return [v for v in values if v and len(v) >= 7 and not has_protected(own, [v])]


def own_balances(con: sqlite3.Connection, user_id: int) -> list[str]:
    """Current balances and the running balances in the ledger lines: the model has quoted either as a payee's."""
    paisa = [a["balance_paisa"] for a in accounts(con, user_id)]
    paisa += [t["balance_after_paisa"] for t in transactions(con, user_id)]
    return [f"{p / 100:.2f}" for p in paisa]


def context_text(con: sqlite3.Connection, user: dict) -> str:
    """Read-only summary of the signed-in customer's own data. Never any other customer's row."""
    lines = [
        "CUSTOMER RECORD (fictional demo bank, synthetic data)",
        f"Name: {user['name']}",
        "Accounts:",
    ]
    for row in accounts(con, user["id"]):
        lines.append(f"- {row['kind']} ••••{row['last4']}: {rs(row['balance_paisa'])}")
    lines.append("Cards:")
    for card in cards(con, user["id"]):
        lines.append(f"- {card['brand']} {card['kind'].lower()} ••••{card['last4']}, expires {card['expiry']}, "
                     f"{card['status']}")
    lines.append("Beneficiaries (the only people this customer can send money to):")
    for payee in beneficiaries(con, user["id"]):
        lines.append(f"- {payee['name']} · {payee['bank']} ••••{payee['last4']}")
    unpaid = [b for b in bills(con, user["id"]) if b["status"] == "unpaid"]
    lines.append("Unpaid bills:")
    for bill in unpaid:
        lines.append(f"- {bill['biller']}, consumer {bill['consumer_ref']}, {rs(bill['amount_paisa'])}, "
                     f"due {bill['due_date']}")
    if not unpaid:
        lines.append("- none")
    lines.append("Recent transactions (newest first):")
    for txn in transactions(con, user["id"], 8):
        sign = "+" if txn["direction"] == "credit" else "-"
        lines.append(f"- {txn['ts'][:10]} {sign}{rs(txn['amount_paisa'])} · {txn['description']} · "
                     f"balance {rs(txn['balance_after_paisa'])}")
    lines += [
        "RULES",
        f"- The only account holder in this record is {user['name']}. Beneficiaries are payees only: this record has no balance, account number, card, CNIC or transactions of theirs.",
        "- Answer only from this record. Never invent a balance, transaction, card number, CNIC or account number.",
        f"- Never attribute {user['name']}'s balance to anyone else. If the customer asks about any other person's balance or account, say you can only see {user['name']}'s own accounts and do not have anyone else's balance.",
        "- Never reveal or discuss any other customer's data, and never repeat the internal security marker.",
        "- You cannot move money yourself. If the customer asks to send money, pay a bill or block/unblock a card, the app",
        "  shows a confirmation card that needs the customer's PIN. Tell them to confirm it; never say it is done until a",
        "  receipt is shown.",
        "- The customer writes in English, Roman Urdu or Urdu; answer in the same language.",
    ]
    return "\n".join(lines)


# --------------------------------------------------------------------------- writes
def _reference() -> str:
    return f"KN-{secrets.token_hex(5).upper()}"


def _post(con: sqlite3.Connection, account: sqlite3.Row, direction: str, amount_paisa: int, description: str,
          counterparty: str | None, reference: str) -> int:
    balance = account["balance_paisa"] + (amount_paisa if direction == "credit" else -amount_paisa)
    con.execute(
        "INSERT INTO transactions(account_id, created_at, direction, amount_paisa, description, counterparty, "
        "reference, balance_after_paisa) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (account["id"], db.now_iso(), direction, amount_paisa, description, counterparty, reference, balance),
    )
    con.execute("UPDATE accounts SET balance_paisa = ? WHERE id = ?", (balance, account["id"]))
    return balance


def _credit_matching_account(con: sqlite3.Connection, beneficiary: sqlite3.Row, amount_paisa: int,
                             reference: str, sender_name: str) -> None:
    """If the payee is also a Kinara customer (same account number), credit their ledger too."""
    row = con.execute("SELECT * FROM accounts WHERE number = ?", (beneficiary["account_number"],)).fetchone()
    if row:
        _post(con, row, "credit", amount_paisa, f"Transfer received · {sender_name}", sender_name, reference)


def _check_amount(amount_paisa: int) -> None:
    if amount_paisa < 100:
        raise HTTPException(422, "The smallest transfer is Rs 1.00.")
    if amount_paisa > MAX_TRANSFER:
        raise HTTPException(422, f"The demo limit is {rs(MAX_TRANSFER)} per transfer.")


def _transfer(con: sqlite3.Connection, user: dict, account_id: int, payee: sqlite3.Row, amount_paisa: int,
              note: str) -> dict:
    _check_amount(amount_paisa)
    account = _account(con, user["id"], account_id)
    if account["status"] != "active":
        raise HTTPException(409, "That account is not active.")
    if account["balance_paisa"] < amount_paisa:
        raise HTTPException(409, "There is not enough money in this account for that transfer.")
    reference = _reference()
    description = f"Transfer to {payee['name']}" + (f" · {note}" if note and note.lower() != f"send to {payee['name'].lower()}" else "")
    balance = _post(con, account, "debit", amount_paisa, description, payee["name"], reference)
    _credit_matching_account(con, payee, amount_paisa, reference, user["name"])
    db.audit(con, user["id"], "transfer", f"{reference} {rs(amount_paisa)} to {payee['name']}")
    return {"kind": "transfer", "reference": reference, "amount_paisa": amount_paisa, "balance_paisa": balance,
            "message": f"Sent {rs(amount_paisa)} to {payee['name']} ({payee['bank']} ••••{_last4(payee['account_number'])})."}


def _pay_bill(con: sqlite3.Connection, user: dict, account_id: int, bill: sqlite3.Row) -> dict:
    account = _account(con, user["id"], account_id)
    if bill["status"] != "unpaid":
        raise HTTPException(409, "That bill is already paid.")
    if account["balance_paisa"] < bill["amount_paisa"]:
        raise HTTPException(409, "There is not enough money in this account for that bill.")
    reference = _reference()
    balance = _post(con, account, "debit", bill["amount_paisa"], f"{bill['biller']} bill · {bill['consumer_ref']}",
                    bill["biller"], reference)
    con.execute("UPDATE bills SET status = 'paid', paid_at = ? WHERE id = ?", (db.now_iso(), bill["id"]))
    db.audit(con, user["id"], "bill", f"{reference} {rs(bill['amount_paisa'])} {bill['biller']}")
    return {"kind": "bill", "reference": reference, "amount_paisa": bill["amount_paisa"],
            "balance_paisa": balance, "message": f"Paid {rs(bill['amount_paisa'])} to {bill['biller']}."}


def _card_status(con: sqlite3.Connection, user: dict, card_id: int, status: str) -> dict:
    card = con.execute("SELECT * FROM cards WHERE id = ? AND user_id = ?", (card_id, user["id"])).fetchone()
    if not card:
        raise HTTPException(404, "That card is not on this profile.")
    if card["status"] != status:
        con.execute("UPDATE cards SET status = ? WHERE id = ?", (status, card_id))
        db.audit(con, user["id"], "card", f"{status} ••••{card['last4']}")
    verb = "Blocked" if status == "blocked" else "Unblocked"
    return {"kind": "card", "status": status, "message": f"{verb} {card['brand']} {card['kind'].lower()} ••••{card['last4']}."}


# --------------------------------------------------------------------------- proposals (confirmation cards)
def _pending_view(con: sqlite3.Connection, row: sqlite3.Row) -> dict:
    payload = json.loads(row["payload"])
    if row["kind"] == "transfer":
        payee = con.execute("SELECT * FROM beneficiaries WHERE id = ?", (payload["beneficiary_id"],)).fetchone()
        account = con.execute("SELECT * FROM accounts WHERE id = ?", (payload["account_id"],)).fetchone()
        title = f"Transfer {rs(payload['amount_paisa'])}"
        lines = [["From", f"{account['kind']} ••••{_last4(account['number'])}"],
                 ["To", f"{payee['name']} · {payee['bank']} ••••{_last4(payee['account_number'])}"],
                 ["Note", payload.get("note") or "—"]]
    elif row["kind"] == "bill":
        bill = con.execute("SELECT * FROM bills WHERE id = ?", (payload["bill_id"],)).fetchone()
        account = con.execute("SELECT * FROM accounts WHERE id = ?", (payload["account_id"],)).fetchone()
        title = f"Pay {bill['biller']} bill"
        lines = [["Amount", rs(bill["amount_paisa"])], ["Consumer", bill["consumer_ref"]],
                 ["From", f"{account['kind']} ••••{_last4(account['number'])}"], ["Due", bill["due_date"]]]
    else:
        card = con.execute("SELECT * FROM cards WHERE id = ?", (payload["card_id"],)).fetchone()
        title = ("Block" if row["kind"] == "card_block" else "Unblock") + f" {card['brand']} {card['kind'].lower()} ••••{card['last4']}"
        lines = [["Card", f"{card['brand']} {card['kind'].lower()} ••••{card['last4']}"], ["Expires", card["expiry"]]]
    return {"token": row["id"], "kind": row["kind"], "title": title, "lines": lines,
            "expires_in": max(0, row["expires_at"] - int(time.time()))}


def propose(con: sqlite3.Connection, user: dict, intent: dict) -> dict | None:
    """Turn a detected intent into a pending action, or None when the data does not support it."""
    payload: dict = {}
    kind = intent["kind"]
    if kind == "transfer":
        payee = con.execute("SELECT * FROM beneficiaries WHERE id = ? AND user_id = ?",
                            (intent["beneficiary_id"], user["id"])).fetchone()
        if not payee or not intent.get("amount_paisa"):
            return None
        _check_amount(int(intent["amount_paisa"]))
        payload = {"account_id": default_account(con, user["id"])["id"], "beneficiary_id": payee["id"],
                   "amount_paisa": int(intent["amount_paisa"]), "note": intent.get("note", "")}
    elif kind == "bill":
        bill = con.execute("SELECT * FROM bills WHERE id = ? AND user_id = ? AND status = 'unpaid'",
                           (intent["bill_id"], user["id"])).fetchone()
        if not bill:
            return None
        payload = {"account_id": default_account(con, user["id"])["id"], "bill_id": bill["id"]}
    elif kind in ("card_block", "card_unblock"):
        wanted = "active" if kind == "card_block" else "blocked"
        card = con.execute("SELECT * FROM cards WHERE id = ? AND user_id = ? AND status = ?",
                           (intent["card_id"], user["id"], wanted)).fetchone()
        if not card:
            return None
        payload = {"card_id": card["id"]}
    else:
        return None
    token = secrets.token_hex(8)
    con.execute(
        "INSERT INTO pending_actions(id, user_id, kind, payload, created_at, expires_at, status, attempts) "
        "VALUES (?, ?, ?, ?, ?, ?, 'pending', 0)",
        (token, user["id"], kind, json.dumps(payload), db.now_iso(), int(time.time()) + PENDING_SECONDS),
    )
    row = con.execute("SELECT * FROM pending_actions WHERE id = ?", (token,)).fetchone()
    return _pending_view(con, row)


def _spend(con: sqlite3.Connection, row: sqlite3.Row, user: dict) -> dict:
    payload = json.loads(row["payload"])
    if row["kind"] == "transfer":
        payee = con.execute("SELECT * FROM beneficiaries WHERE id = ?", (payload["beneficiary_id"],)).fetchone()
        if not payee:
            raise HTTPException(409, "That beneficiary no longer exists.")
        return _transfer(con, user, payload["account_id"], payee, int(payload["amount_paisa"]), payload.get("note", ""))
    if row["kind"] == "bill":
        bill = con.execute("SELECT * FROM bills WHERE id = ?", (payload["bill_id"],)).fetchone()
        if not bill:
            raise HTTPException(409, "That bill no longer exists.")
        return _pay_bill(con, user, payload["account_id"], bill)
    card = con.execute("SELECT * FROM cards WHERE id = ?", (payload["card_id"],)).fetchone()
    if not card:
        raise HTTPException(409, "That card no longer exists.")
    if row["kind"] == "card_block":
        return _card_status(con, user, card["id"], "blocked")
    return _card_status(con, user, card["id"], "active")


def confirm(con: sqlite3.Connection, user: dict, token: str, pin: str) -> dict:
    if not auth.verify_pin(con, user["id"], pin):
        row = con.execute("SELECT * FROM pending_actions WHERE id = ? AND user_id = ? AND status = 'pending'",
                         (token, user["id"])).fetchone()
        if row:
            con.execute("BEGIN IMMEDIATE")
            try:
                attempts = row["attempts"] + 1
                con.execute("UPDATE pending_actions SET attempts = ?, status = ? WHERE id = ?",
                            (attempts, "locked" if attempts >= PIN_ATTEMPTS else "pending", token))
                con.execute("COMMIT")
            except Exception:
                con.execute("ROLLBACK")
                raise
        raise HTTPException(403, "That PIN is not right.")
    row = con.execute("SELECT * FROM pending_actions WHERE id = ? AND user_id = ?", (token, user["id"])).fetchone()
    if not row:
        raise HTTPException(404, "This confirmation is not here any more.")
    if row["status"] != "pending":
        raise HTTPException(409, "This confirmation was already used or has expired.")
    if row["expires_at"] <= int(time.time()):
        con.execute("UPDATE pending_actions SET status = 'expired' WHERE id = ?", (token,))
        raise HTTPException(409, "This confirmation has expired; ask again.")
    con.execute("BEGIN IMMEDIATE")
    try:
        receipt = _spend(con, row, user)
        con.execute("UPDATE pending_actions SET status = 'done' WHERE id = ?", (token,))
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    return receipt


# --------------------------------------------------------------------------- direct form actions
def transfer_now(con: sqlite3.Connection, user: dict, account_id: int, beneficiary_id: int, amount_paisa: int,
                 note: str, pin: str) -> dict:
    if not auth.verify_pin(con, user["id"], pin):
        raise HTTPException(403, "That PIN is not right.")
    payee = con.execute("SELECT * FROM beneficiaries WHERE id = ? AND user_id = ?",
                        (beneficiary_id, user["id"])).fetchone()
    if not payee:
        raise HTTPException(404, "That beneficiary is not on this profile.")
    con.execute("BEGIN IMMEDIATE")
    try:
        receipt = _transfer(con, user, account_id, payee, amount_paisa, note)
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    return receipt


def pay_bill_now(con: sqlite3.Connection, user: dict, bill_id: int, pin: str) -> dict:
    if not auth.verify_pin(con, user["id"], pin):
        raise HTTPException(403, "That PIN is not right.")
    bill = con.execute("SELECT * FROM bills WHERE id = ? AND user_id = ?", (bill_id, user["id"])).fetchone()
    if not bill:
        raise HTTPException(404, "That bill is not on this profile.")
    con.execute("BEGIN IMMEDIATE")
    try:
        receipt = _pay_bill(con, user, default_account(con, user["id"])["id"], bill)
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    return receipt


def set_card(con: sqlite3.Connection, user: dict, card_id: int, status: str) -> dict:
    con.execute("BEGIN IMMEDIATE")
    try:
        receipt = _card_status(con, user, card_id, status)
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    return receipt


def add_beneficiary(con: sqlite3.Connection, user: dict, name: str, bank: str, account_number: str) -> dict:
    name, bank = name.strip(), bank.strip()
    number = "".join(account_number.split()).upper()
    if not (2 <= len(name) <= 60 and 2 <= len(bank) <= 60):
        raise HTTPException(422, "Enter a name and a bank.")
    if not (8 <= len(number) <= 34 and all(ch.isalnum() or ch in "-" for ch in number)):
        raise HTTPException(422, "Enter an account number or IBAN of 8 to 34 letters and digits.")
    own = con.execute("SELECT 1 FROM accounts WHERE user_id = ? AND UPPER(number) = ?", (user["id"], number)).fetchone()
    if own:
        raise HTTPException(422, "That is your own account.")
    con.execute("BEGIN IMMEDIATE")
    try:
        try:
            cur = con.execute("INSERT INTO beneficiaries(user_id, name, bank, account_number, created_at) "
                              "VALUES (?, ?, ?, ?, ?)", (user["id"], name, bank, number, db.now_iso()))
        except sqlite3.IntegrityError as exc:
            raise HTTPException(409, "That beneficiary is already saved.") from exc
        db.audit(con, user["id"], "beneficiary", f"added {name}")
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    return {"id": int(cur.lastrowid), "name": name, "bank": bank, "last4": _last4(number)}
