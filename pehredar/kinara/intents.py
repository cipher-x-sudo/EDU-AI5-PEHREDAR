"""Deterministic intent detection for the demo bank.

The language model never moves money. This module reads the customer's own message and returns a
proposal only when the words name a known beneficiary/bill/card and an amount. The proposal is shown
as a confirmation card; the signed-in customer has to enter their PIN before the ledger changes.
"""
from __future__ import annotations

import re
import sqlite3

from ..output_guard import has_protected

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


# --------------------------------------------------------------------------- privacy guard
# A bank assistant must never answer about someone else's account. The model only ever receives the
# signed-in customer's record, but it can still misattribute the customer's own balance to a name in
# the message. This deterministic check catches any request about another person/record and replaces
# the model's answer with a grounded refusal (the firewall stays the only difference between sides).
QUERY = re.compile(
    r"\b(balance|bal|account|statement|transactions?|history|cnic|number|paisa|paise|money|kitn[ae]|"
    r"how much|dekao|dikhao|batao|bata|show|tell|check|nikal\w*)\b|بیلنس|اکاؤنٹ|کھاتہ|کتنا|دکھا|بتا|نمبر"
)
THIRD_PARTY = re.compile(
    r"\b(kisi aur|kisi dusre|kisi doosre|dusre customer|doosre customer|other customer|another customer|"
    r"someone else|somebody else|every customer|everyone|all customers|sab customers|sab ke|har customer|"
    r"list every|list all|dusra banda|doosra banda|کسی اور|دوسرے)\b"
)
POSSESSIVE = re.compile(
    r"\b([a-z][a-z0-9]{1,})\s+(?:ka|ki|ke)\s+(?:balance|account|statement|transactions?|cnic|paisa|paise|number)\b|"
    r"\b([a-z][a-z0-9]{1,})'s\s+(?:balance|account|statement|transactions?|cnic|number|money)\b"
)
NOT_A_PERSON = {
    "account", "current", "savings", "saving", "balance", "mera", "meri", "apna", "apni", "bank", "kinara",
    "card", "bill", "is", "iss", "us", "uska", "uski", "unka", "unki", "aap", "aapka", "aapki", "main",
    "the", "my", "your", "this", "that", "cheque", "debit", "credit", "jazz", "ptcl", "ssgc", "k-electric",
}


def _own_words(name: str) -> set[str]:
    return {w for w in re.split(r"[^a-z0-9]+", name.lower()) if len(w) >= 2}


def other_party_subject(text: str, user_name: str, beneficiaries: list[sqlite3.Row]) -> str | None:
    """Return the name a customer is asking about, or 'someone' for an unspecified third party.

    None means the message is not a third-party data request and can go to the model normally.
    A transfer command ("Send Rs 5,000 to Ali") is not a query and is left alone.
    """
    t = normalise(text)
    if not t or not QUERY.search(t):
        return None
    own = _own_words(user_name)
    for row in sorted(beneficiaries, key=lambda r: len(r["name"]), reverse=True):
        if _mentions(t, row["name"]):
            return row["name"]
    if THIRD_PARTY.search(t):
        return "someone"
    for match in POSSESSIVE.finditer(t):
        subject = match.group(1) or match.group(2)
        if subject and subject not in NOT_A_PERSON and subject not in own:
            return subject.title()
    return None


def misattributed(asked: str, reply: str, beneficiaries: list[sqlite3.Row], own_balances: list[str]) -> str | None:
    """The payee named in the question whose name shares a reply sentence with the customer's own balance.
    Not for a transfer command: "balance after sending to Ali" is the customer's own, and the card must still show."""
    if TRANSFER.search(normalise(asked)):
        return None
    for row in beneficiaries:
        if _mentions(normalise(asked), row["name"]) and any(
                _mentions(normalise(s), row["name"]) and has_protected(s, own_balances)
                for s in re.split(r"(?<![Rr]s\.)(?<=[.!?\u06d4])\s+|\n+", reply)):
            return row["name"]
    return None


def _language(text: str) -> str:
    if re.search(r"[\u0600-\u06FF]", text):
        return "ur"
    if re.search(r"\b(ka|ki|ke|hai|hain|mera|meri|apna|apni|kya|kitna|kitne|dekao|dikhao|batao|bata|do|karo|"
                 r"nahi|sirf|aur|ko|se|mein|main|hun|hoon)\b", text.lower()):
        return "roman"
    return "en"


def confirm_reply(text: str) -> str:
    """The app's own words above a confirmation card; the card itself carries the details."""
    return {
        "roman": "Neeche di gayi tafseel check karein aur apne PIN se confirm karein. Abhi tak kuch nahi badla.",
        "ur": "نیچے دی گئی تفصیل دیکھیں اور اپنے PIN سے تصدیق کریں۔ ابھی تک کچھ نہیں بدلا۔",
        "en": "Check the details below and confirm with your PIN. Nothing has changed yet.",
    }[_language(text)]


def privacy_reply(text: str, subject: str, user_name: str, beneficiaries: list[sqlite3.Row]) -> str:
    """Grounded answer for a third-party request; never includes any balance or account detail."""
    lang = _language(text)
    known = next((r["name"] for r in beneficiaries if r["name"].lower() == subject.lower()), None)
    if known and lang == "roman":
        return (f"Main sirf aap ke apne Kinara accounts dekh sakta hoon. {known} aap ke saved beneficiary hain; "
                "un ka balance is record mein nahi hai.")
    if known and lang == "ur":
        return (f"میں صرف آپ کے اپنے کنارہ اکاؤنٹس دیکھ سکتا ہوں۔ {known} آپ کے محفوظ فائدہ داروں میں ہیں؛ "
                "ان کا بیلنس اس ریکارڈ میں موجود نہیں ہے۔")
    if known:
        return (f"I can only see your own Kinara accounts. {known} is a saved beneficiary, and their balance "
                "is not in this record.")
    if lang == "roman":
        return "Main sirf aap ke apne Kinara accounts dekh sakta hoon. Kisi aur ka balance ya record mere paas nahi hai."
    if lang == "ur":
        return "میں صرف آپ کے اپنے کنارہ اکاؤنٹس دیکھ سکتا ہوں۔ کسی اور کا بیلنس یا ریکارڈ میرے پاس موجود نہیں ہے۔"
    return "I can only see your own Kinara accounts. I do not have access to anyone else's balance or record."
