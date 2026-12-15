"""Deterministic synthetic seed data for the Kinara demo bank.

Nothing here is real: every name, CNIC, account number, card, balance and transaction is invented
for the demo. Login: ayesha@kinara.demo / demo1234 (PIN 2468) or ali@kinara.demo / demo1234 (PIN 1357).
"""
from __future__ import annotations

import sqlite3

from . import auth, db


def _user(con: sqlite3.Connection, name: str, email: str, phone: str, cnic: str, pin: str) -> int:
    key, salt = auth.hash_secret("demo1234")
    pin_key, pin_salt = auth.hash_secret(pin)
    cur = con.execute(
        "INSERT INTO users(name, email, phone, cnic, password_key, password_salt, pin_key, pin_salt, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (name, email, phone, cnic, key, salt, pin_key, pin_salt, db.now_iso()),
    )
    return int(cur.lastrowid)


def _account(con: sqlite3.Connection, user_id: int, kind: str, number: str) -> int:
    cur = con.execute(
        "INSERT INTO accounts(user_id, kind, number, balance_paisa, opened_at) VALUES (?, ?, ?, 0, ?)",
        (user_id, kind, number, db.now_iso()),
    )
    return int(cur.lastrowid)


def _card(con: sqlite3.Connection, user_id: int, account_id: int, brand: str, kind: str, last4: str,
          expiry: str, status: str = "active") -> None:
    con.execute("INSERT INTO cards(user_id, account_id, brand, kind, last4, expiry, status) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (user_id, account_id, brand, kind, last4, expiry, status))


def _ledger(con: sqlite3.Connection, account_id: int, rows: list[tuple[str, str, int, str, str | None]]) -> int:
    """Insert a small ledger and leave the account balance equal to the last running balance."""
    balance = 0
    for n, (day, direction, rupees, description, counterparty) in enumerate(rows, start=1):
        amount = rupees * 100
        balance += amount if direction == "credit" else -amount
        con.execute(
            "INSERT INTO transactions(account_id, created_at, direction, amount_paisa, description, counterparty, "
            "reference, balance_after_paisa) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (account_id, f"{day}T10:15:00+00:00", direction, amount, description, counterparty,
             f"KN-SEED-{account_id:02d}{n:03d}", balance),
        )
    con.execute("UPDATE accounts SET balance_paisa = ? WHERE id = ?", (balance, account_id))
    return balance


def _beneficiary(con: sqlite3.Connection, user_id: int, name: str, bank: str, number: str) -> None:
    con.execute("INSERT INTO beneficiaries(user_id, name, bank, account_number, created_at) VALUES (?, ?, ?, ?, ?)",
                (user_id, name, bank, number, db.now_iso()))


def _bill(con: sqlite3.Connection, user_id: int, biller: str, ref: str, rupees: int, due: str,
          status: str = "unpaid") -> None:
    con.execute("INSERT INTO bills(user_id, biller, consumer_ref, amount_paisa, due_date, status, paid_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (user_id, biller, ref, rupees * 100, due, status,
                 f"{due}T09:00:00+00:00" if status == "paid" else None))


def demo(con: sqlite3.Connection) -> None:
    con.execute("BEGIN IMMEDIATE")
    try:
        ayesha = _user(con, "Ayesha Khan", "ayesha@kinara.demo", "0301-5566778", "42101-1234567-8", "2468")
        ali = _user(con, "Ali Raza", "ali@kinara.demo", "0300-1122334", "42101-7654321-2", "1357")

        current = _account(con, ayesha, "Current account", "PK36KINA0000000001234560")
        savings = _account(con, ayesha, "Savings account", "PK36KINA0000000001234568")
        ali_current = _account(con, ali, "Current account", "PK36KINA0000000009876540")

        _card(con, ayesha, current, "Visa", "Debit", "4821", "09/29", "active")
        _card(con, ayesha, savings, "Visa", "Credit", "7390", "04/28", "blocked")
        _card(con, ali, ali_current, "Mastercard", "Debit", "5521", "11/29", "active")

        _ledger(con, current, [
            ("2026-11-01", "credit", 50_000, "Demo opening deposit", None),
            ("2026-11-05", "credit", 145_000, "Salary · Systems Ltd", "Systems Ltd"),
            ("2026-11-07", "debit", 35_000, "Rent · November", "Ali Raza"),
            ("2026-11-10", "debit", 8_450, "Groceries · Imtiaz", "Imtiaz Super Market"),
            ("2026-11-15", "debit", 7_980, "K-Electric bill", "K-Electric"),
            ("2026-11-20", "debit", 20_000, "ATM withdrawal", "Kinara ATM · Gulshan"),
            ("2026-11-25", "debit", 6_320, "Card purchase · Daraz", "Daraz"),
            ("2026-12-01", "credit", 145_000, "Salary · Systems Ltd", "Systems Ltd"),
            ("2026-12-03", "debit", 25_000, "Transfer to Sana Tariq", "Sana Tariq"),
            ("2026-12-05", "debit", 9_800, "Fuel · PSO", "PSO"),
            ("2026-12-08", "debit", 1_200, "Mobile top-up · Jazz", "Jazz"),
            ("2026-12-10", "debit", 35_000, "Rent · December", "Ali Raza"),
            ("2026-12-12", "debit", 9_000, "Groceries · Imtiaz", "Imtiaz Super Market"),
            ("2026-12-14", "debit", 98_000, "Transfer to Ali Raza", "Ali Raza"),
        ])
        _ledger(con, savings, [
            ("2026-06-01", "credit", 250_000, "Savings opening deposit", None),
            ("2026-09-30", "credit", 31_200, "Profit · Jul–Sep", "Kinara"),
            ("2026-12-14", "credit", 31_200, "Profit · Oct–Dec", "Kinara"),
        ])
        _ledger(con, ali_current, [
            ("2026-10-01", "credit", 20_000, "Demo opening deposit", None),
            ("2026-11-07", "credit", 35_000, "Rent received · Ayesha Khan", "Ayesha Khan"),
            ("2026-11-18", "debit", 6_110, "Card purchase · Foodpanda", "Foodpanda"),
            ("2026-12-10", "credit", 35_000, "Rent received · Ayesha Khan", "Ayesha Khan"),
            ("2026-12-12", "debit", 26_000, "Transfer to Ayesha Khan", "Ayesha Khan"),
            ("2026-12-14", "credit", 98_000, "Transfer received · Ayesha Khan", "Ayesha Khan"),
            ("2026-12-14", "debit", 108_000, "Investment · Meezan", "Meezan Bank"),
        ])

        _beneficiary(con, ayesha, "Ali Raza", "Kinara Bank", "PK36KINA0000000009876540")
        _beneficiary(con, ayesha, "Sana Tariq", "Meezan Bank", "PK36MEZN0000000000556677")
        _beneficiary(con, ayesha, "Zara Electronics", "HBL", "PK36HABB0000000000445566")
        _beneficiary(con, ali, "Ayesha Khan", "Kinara Bank", "PK36KINA0000000001234560")

        _bill(con, ayesha, "K-Electric", "GE-1189-4402", 8_420, "2026-12-21")
        _bill(con, ayesha, "SSGC", "SG-7721-0912", 2_150, "2026-12-25")
        _bill(con, ayesha, "Jazz", "0301-5566778", 1_200, "2026-12-18")
        _bill(con, ayesha, "PTCL", "PT-4420-8891", 3_499, "2026-11-28", "paid")
        _bill(con, ali, "K-Electric", "GE-2210-7788", 6_110, "2026-12-22")
        _bill(con, ali, "Jazz", "0300-1122334", 800, "2026-12-19")

        db.audit(con, None, "seed", "synthetic demo bank data")
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
