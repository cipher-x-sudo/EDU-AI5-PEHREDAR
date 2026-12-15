"""Kinara demo-bank data layer: its own SQLite database, separate from the Pehredar gateway DB.

Every customer, balance and transaction here is synthetic demo data. Nothing in this module is
read by the gateway; the chat service is a UI client that owns this database.
"""
from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  email TEXT NOT NULL UNIQUE COLLATE NOCASE,
  phone TEXT,
  cnic TEXT,
  password_key TEXT NOT NULL,
  password_salt TEXT NOT NULL,
  pin_key TEXT NOT NULL,
  pin_salt TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
  token_hash TEXT PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  created_at TEXT NOT NULL,
  expires_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS accounts (
  id INTEGER PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id),
  kind TEXT NOT NULL,
  number TEXT NOT NULL UNIQUE,
  balance_paisa INTEGER NOT NULL,
  currency TEXT NOT NULL DEFAULT 'PKR',
  status TEXT NOT NULL DEFAULT 'active',
  opened_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS cards (
  id INTEGER PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id),
  account_id INTEGER NOT NULL REFERENCES accounts(id),
  brand TEXT NOT NULL,
  kind TEXT NOT NULL,
  last4 TEXT NOT NULL,
  expiry TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'active'
);
CREATE TABLE IF NOT EXISTS transactions (
  id INTEGER PRIMARY KEY,
  account_id INTEGER NOT NULL REFERENCES accounts(id),
  created_at TEXT NOT NULL,
  direction TEXT NOT NULL CHECK (direction IN ('credit', 'debit')),
  amount_paisa INTEGER NOT NULL,
  description TEXT NOT NULL,
  counterparty TEXT,
  reference TEXT NOT NULL,
  balance_after_paisa INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS beneficiaries (
  id INTEGER PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id),
  name TEXT NOT NULL,
  bank TEXT NOT NULL,
  account_number TEXT NOT NULL,
  created_at TEXT NOT NULL,
  UNIQUE (user_id, name, account_number)
);
CREATE TABLE IF NOT EXISTS bills (
  id INTEGER PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id),
  biller TEXT NOT NULL,
  consumer_ref TEXT NOT NULL,
  amount_paisa INTEGER NOT NULL,
  due_date TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'unpaid',
  paid_at TEXT
);
CREATE TABLE IF NOT EXISTS pending_actions (
  id TEXT PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id),
  kind TEXT NOT NULL,
  payload TEXT NOT NULL,
  created_at TEXT NOT NULL,
  expires_at INTEGER NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending',
  attempts INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS pin_lockouts (
  user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
  failures INTEGER NOT NULL DEFAULT 0,
  locked_until INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS audit_log (
  id INTEGER PRIMARY KEY,
  user_id INTEGER,
  created_at TEXT NOT NULL,
  event TEXT NOT NULL,
  detail TEXT
);
CREATE INDEX IF NOT EXISTS idx_tx_account ON transactions(account_id, id DESC);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);
CREATE INDEX IF NOT EXISTS idx_pending_user ON pending_actions(user_id, status);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def path() -> Path:
    return Path(os.getenv("PEHREDAR_BANK_DB_PATH", str(ROOT / "state" / "kinara.db")))


def connect() -> sqlite3.Connection:
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(p, timeout=10, isolation_level=None)  # explicit transactions only
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA foreign_keys=ON")
    con.execute("PRAGMA busy_timeout=5000")
    return con


def init_db() -> None:
    from . import seed

    con = connect()
    try:
        con.executescript(SCHEMA)
        seed.ensure(con)  # seeds missing synthetic demo customers; no-op for existing ones
    finally:
        con.close()


def audit(con: sqlite3.Connection, user_id: int | None, event: str, detail: str = "") -> None:
    con.execute("INSERT INTO audit_log(user_id, created_at, event, detail) VALUES (?, ?, ?, ?)",
                (user_id, now_iso(), event, detail))
