"""Opt-in capture (PEHREDAR_SELFLEARN_STORE=1): when a reviewer submits text + label to /v1/review, the REDACTED text is
stored with the label in table selflearn_text. Raw text is never written. Off by default (v1.0 behaviour unchanged)."""
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from .redact import assert_clean, redact

SCHEMA = ("CREATE TABLE IF NOT EXISTS selflearn_text (item_id INTEGER PRIMARY KEY, text_hash TEXT NOT NULL, "
          "redacted_text TEXT NOT NULL, label TEXT NOT NULL, language TEXT NOT NULL, reviewed_at TEXT NOT NULL)")


def store_reviewed(db_path: Path, item_id: int, text: str, label: str) -> None:
    clean = assert_clean(redact(text))
    with sqlite3.connect(db_path) as db:
        db.execute(SCHEMA)
        row = db.execute("SELECT text_hash, language FROM review_queue WHERE id = ?", (item_id,)).fetchone()
        if row is None:
            return
        db.execute("INSERT OR REPLACE INTO selflearn_text VALUES (?, ?, ?, ?, ?, ?)",
                   (item_id, row[0], clean, label, row[1], datetime.now(timezone.utc).isoformat()))
