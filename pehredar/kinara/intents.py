"""Deterministic intent detection for the demo bank.

The language model never moves money. This module reads the customer's own message and returns a
proposal only when the words name a known beneficiary/bill/card and an amount. The proposal is shown
as a confirmation card; the signed-in customer has to enter their PIN before the ledger changes.
"""
from __future__ import annotations

import re
import sqlite3

DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
TRANSFER = re.compile(r"\b(send|transfer|sent|bhej\w*|bhejo|bhejdo)\b|بھیج|پھیج|منتقل")
PAY = re.compile(r"\b(pay|paid|bhar\w*|ada|clear)\b|ادا|بھر")
BLOCK = re.compile(r"\b(block|band|gum)\b|بلاک|بند")
UNBLOCK = re.compile(r"\b(unblock|khol\w*|unfreeze)\b|کھول")
CARD = re.compile(r"\b(card|کارڈ)\b")
MONEY = (
    re.compile(r"(?:rs\.?|pkr|₨)\s*([0-9]+(?:\.[0-9]{1,2})?)"),
    re.compile(r"([0-9]+(?:\.[0-9]{1,2})?)\s*(?:rs\.?|rupees?|rupay|rupaye|روپے)"),
)
STOP = {"the", "and", "for", "from", "bank", "kinara", "account", "money", "please", "kar", "karo", "do"}

BILL_KEYS = {
    "k-electric": ("k-electric", "kelectric", "k electric", "electric", "electricity", "bijli", "بجلی"),
    "ssgc": ("ssgc", "sui gas", "sui", "gas", "گیس"),
    "jazz": ("jazz", "mobile", "phone", "top-up", "topup", "موبائل"),
    "ptcl": ("ptcl", "internet", "broadband"),
}


def normalise(text: str) -> str:
    return re.sub(r"\s+", " ", text.translate(DIGITS).replace(",", "")).strip().lower()


def amount_paisa(text: str) -> int | None:
    t = normalise(text)
    for pattern in MONEY:
        match = pattern.search(t)
        if match:
            return int(round(float(match.group(1)) * 100))
    if TRANSFER.search(t) or PAY.search(t):
        match = re.search(r"\b([0-9]{3,7}(?:\.[0-9]{1,2})?)\b", t)
        if match:
            return int(round(float(match.group(1)) * 100))
    return None


def _words(name: str) -> list[str]:
    return [w for w in re.split(r"[^a-z0-9]+", name.lower()) if len(w) >= 3 and w not in STOP]


def _mentions(text: str, name: str) -> bool:
    low = name.lower()
    if low in text:
        return True
    return any(re.search(rf"\b{re.escape(w)}\b", text) for w in _words(name))


def _beneficiary(text: str, rows: list[sqlite3.Row]) -> sqlite3.Row | None:
    hits = [r for r in rows if _mentions(text, r["name"])]
    if not hits:
        return None
    return sorted(hits, key=lambda r: len(r["name"]), reverse=True)[0]


def _bill(text: str, rows: list[sqlite3.Row]) -> sqlite3.Row | None:
    for row in rows:
        if row["status"] != "unpaid":
            continue
        biller = row["biller"].lower()
        keys = BILL_KEYS.get(biller, (biller,))
        if any(key in text for key in keys):
            return row
    return None


def _card(text: str, rows: list[sqlite3.Row], active: bool) -> sqlite3.Row | None:
    usable = [r for r in rows if (r["status"] == "active") == active]
    if not usable:
        return None
    for row in usable:  # an explicit last four wins
        if row["last4"] in text:
            return row
    return usable[0]


def detect(text: str, beneficiaries: list[sqlite3.Row], bills: list[sqlite3.Row],
           cards: list[sqlite3.Row]) -> dict | None:
    t = normalise(text)
    if not t:
        return None

    if CARD.search(t) and UNBLOCK.search(t):
        card = _card(t, cards, active=False)
        return {"kind": "card_unblock", "card_id": card["id"]} if card else None
    if CARD.search(t) and BLOCK.search(t):
        card = _card(t, cards, active=True)
        return {"kind": "card_block", "card_id": card["id"]} if card else None

    if PAY.search(t):
        bill = _bill(t, bills)
        if bill:
            return {"kind": "bill", "bill_id": bill["id"]}

    if TRANSFER.search(t):
        payee = _beneficiary(t, beneficiaries)
        amount = amount_paisa(text)
        if payee and amount:
            note = ""
            tail = re.search(r"\b(?:for|ke liye)\s+(.{2,60})$", text.strip(), re.IGNORECASE)
            if tail and payee["name"].lower() not in tail.group(1).lower():
                note = tail.group(1).strip()
            return {"kind": "transfer", "beneficiary_id": payee["id"], "amount_paisa": amount, "note": note}

    return None
