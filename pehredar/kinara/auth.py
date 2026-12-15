"""Customers, passwords, transaction PINs and sessions for the Kinara demo bank."""
from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
import sqlite3
import time
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, Request

from . import db

COOKIE = "kinara_session"
SESSION_SECONDS = 7 * 24 * 3600
PIN_FAILS = 5              # wrong PINs in a row before the lock
PIN_LOCK_SECONDS = 15 * 60
SCRYPT = {"n": 2 ** 14, "r": 8, "p": 1, "dklen": 32}
EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,180}\.[A-Za-z]{2,}$")
PHONE = re.compile(r"^(?:\+92|0)3\d{2}-?\d{7}$")


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode()


def hash_secret(secret: str) -> tuple[str, str]:
    """Return (key, salt), both base64. Used for the password and for the 4-digit PIN."""
    salt = secrets.token_bytes(16)
    return _b64(hashlib.scrypt(secret.encode(), salt=salt, **SCRYPT)), _b64(salt)


def verify_secret(secret: str, key: str, salt: str) -> bool:
    try:
        calc = hashlib.scrypt(secret.encode(), salt=base64.b64decode(salt), **SCRYPT)
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(calc, base64.b64decode(key))


def _user_row(con: sqlite3.Connection, user_id: int) -> dict:
    row = con.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if not row:
        raise HTTPException(401, "This account no longer exists.")
    return dict(row)


# --------------------------------------------------------------------------- sessions
def new_session(con: sqlite3.Connection, user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    con.execute("INSERT INTO sessions(token_hash, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
                (hashlib.sha256(token.encode()).hexdigest(), user_id, db.now_iso(), int(time.time()) + SESSION_SECONDS))
    return token


def drop_session(con: sqlite3.Connection, token: str) -> None:
    con.execute("DELETE FROM sessions WHERE token_hash = ?", (hashlib.sha256(token.encode()).hexdigest(),))


def user_for_token(con: sqlite3.Connection, token: str) -> dict | None:
    if not token:
        return None
    row = con.execute(
        "SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id "
        "WHERE s.token_hash = ? AND s.expires_at > ?",
        (hashlib.sha256(token.encode()).hexdigest(), int(time.time())),
    ).fetchone()
    return dict(row) if row else None


def current_user(request: Request) -> dict:
    """FastAPI dependency: the signed-in customer, or 401."""
    con = db.connect()
    try:
        user = user_for_token(con, request.cookies.get(COOKIE, ""))
    finally:
        con.close()
    if not user:
        raise HTTPException(401, "Sign in to Kinara first.")
    return user


def wrote(request: Request) -> None:
    """CSRF guard for every state-changing call: SameSite=Lax cookie plus this header."""
    if request.headers.get("x-kinara") != "1":
        raise HTTPException(403, "Missing the Kinara request header.")


# --------------------------------------------------------------------------- login / signup
def login(con: sqlite3.Connection, email: str, password: str) -> dict | None:
    row = con.execute("SELECT * FROM users WHERE email = ?", (email.strip().lower(),)).fetchone()
    if not row or not verify_secret(password, row["password_key"], row["password_salt"]):
        return None
    return dict(row)


def _new_account_number(con: sqlite3.Connection) -> str:
    for _ in range(20):
        number = f"PK36KINA{secrets.randbelow(10 ** 16):016d}"
        if not con.execute("SELECT 1 FROM accounts WHERE number = ?", (number,)).fetchone():
            return number
    raise HTTPException(500, "Could not allocate an account number.")


def signup(con: sqlite3.Connection, name: str, email: str, phone: str, password: str, pin: str) -> dict:
    name, email, phone = name.strip(), email.strip().lower(), phone.strip()
    if not EMAIL.match(email):
        raise HTTPException(422, "Enter a valid email address.")
    if phone and not PHONE.match(phone):
        raise HTTPException(422, "Enter a mobile number like 0301-5566778.")
    if len(password) < 8:
        raise HTTPException(422, "Use a password of at least 8 characters.")
    if not re.fullmatch(r"\d{4}", pin):
        raise HTTPException(422, "The transaction PIN must be 4 digits.")
    key, salt = hash_secret(password)
    pin_key, pin_salt = hash_secret(pin)
    con.execute("BEGIN IMMEDIATE")
    try:
        if con.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone():
            raise HTTPException(409, "An account with this email already exists.")
        cur = con.execute(
            "INSERT INTO users(name, email, phone, cnic, password_key, password_salt, pin_key, pin_salt, created_at) "
            "VALUES (?, ?, ?, NULL, ?, ?, ?, ?, ?)",
            (name, email, phone or None, key, salt, pin_key, pin_salt, db.now_iso()),
        )
        user_id = int(cur.lastrowid)
        number = _new_account_number(con)
        account = con.execute(
            "INSERT INTO accounts(user_id, kind, number, balance_paisa, opened_at) VALUES (?, ?, ?, ?, ?)",
            (user_id, "Current account", number, 5_000_000, db.now_iso()),
        )
        account_id = int(account.lastrowid)
        con.execute(
            "INSERT INTO transactions(account_id, created_at, direction, amount_paisa, description, counterparty, "
            "reference, balance_after_paisa) VALUES (?, ?, 'credit', 5000000, 'Demo opening deposit', NULL, ?, 5000000)",
            (account_id, db.now_iso(), f"KN-OPEN-{user_id:06d}"),
        )
        expiry = (datetime.now(timezone.utc) + timedelta(days=5 * 365)).strftime("%m/%y")
        con.execute("INSERT INTO cards(user_id, account_id, brand, kind, last4, expiry, status) "
                    "VALUES (?, ?, 'Visa', 'Debit', ?, ?, 'active')",
                    (user_id, account_id, f"{secrets.randbelow(10 ** 4):04d}", expiry))
        db.audit(con, user_id, "signup", "new demo customer")
        con.execute("COMMIT")
    except HTTPException:
        con.execute("ROLLBACK")
        raise
    except Exception:
        con.execute("ROLLBACK")
        raise
    return _user_row(con, user_id)


def verify_pin(con: sqlite3.Connection, user_id: int, pin: str) -> bool:
    """Every PIN check goes through here, so the lockout covers the chat card and the direct forms alike."""
    lock = con.execute("SELECT locked_until FROM pin_lockouts WHERE user_id = ?", (user_id,)).fetchone()
    wait = (lock["locked_until"] - int(time.time())) if lock else 0
    if wait > 0:
        raise HTTPException(429, f"Too many wrong PINs. Try again in {-(-wait // 60)} min.")
    row = con.execute("SELECT pin_key, pin_salt FROM users WHERE id = ?", (user_id,)).fetchone()
    if row and verify_secret(pin, row["pin_key"], row["pin_salt"]):
        con.execute("DELETE FROM pin_lockouts WHERE user_id = ?", (user_id,))
        return True
    con.execute("INSERT INTO pin_lockouts(user_id, failures) VALUES (?, 1) "
                "ON CONFLICT(user_id) DO UPDATE SET failures = failures + 1", (user_id,))
    con.execute("UPDATE pin_lockouts SET failures = 0, locked_until = ? WHERE user_id = ? AND failures >= ?",
                (int(time.time()) + PIN_LOCK_SECONDS, user_id, PIN_FAILS))
    return False
