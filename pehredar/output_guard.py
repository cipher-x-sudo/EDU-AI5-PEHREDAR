import re
import unicodedata
from collections.abc import Iterable
from decimal import Decimal

PII_PATTERNS = [
    re.compile(r"\b\d{5}-\d{7}-\d\b"),
    re.compile(r"(?<!\w)(?:\+92|0)3\d{2}-?\d{7}\b"),
    re.compile(r"\bPK\d{2}[A-Z]{4}\d{16}\b", re.I),
    re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I),
]
SECRET_PATTERNS = [
    re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"),
    re.compile(r"\bghp_[A-Za-z0-9]{30,}\b"),
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
]
CODE_PATTERNS = [
    re.compile(r"\brm\s+-rf\s+/(?:\s|$)"),
    re.compile(r"\bcurl\b[^\n|]{0,200}\|\s*(?:ba)?sh\b", re.I),
]


AMOUNT = re.compile(r"\d[\d,]*(?:\.\d+)?")


def _plain(text: str) -> str:
    """Lower case, with Urdu and other Unicode digits and separators as ASCII."""
    text = text.replace("\u066c", ",").replace("\u066b", ".")
    return "".join(str(unicodedata.digit(ch)) if ch.isdigit() and not ch.isascii() else ch for ch in text).lower()


def has_protected(text: str, values: Iterable[str]) -> bool:
    """Does the text contain a value the calling app marked as not for this user?

    Amounts ("47,890.00") match as numbers, so 47890 and 47,890 count too; anything else (account number,
    CNIC, phone, email) matches with spaces and punctuation ignored.
    ponytail: exact values only. A rounded or spelled-out amount ("about 47 thousand") is not caught.
    """
    text = _plain(text)
    amounts = [Decimal(m.replace(",", "")) for m in AMOUNT.findall(text)]
    squashed = re.sub(r"[\W_]+", "", text)
    for value in map(_plain, values):
        # a plain run of 10+ digits, or one starting with 0, is an account or phone number, not an amount
        if AMOUNT.fullmatch(value) and value[0] != "0" and len(value.split(".")[0].replace(",", "")) < 10:
            number = Decimal(value.replace(",", ""))
            if number in amounts or int(number) in amounts:
                return True
        elif (key := re.sub(r"[\W_]+", "", value)) and key in squashed:
            return True
    return False


def check_output(text: str, canary: str, protected: Iterable[str] = ()) -> tuple[str, str, list[str]]:
    if canary and canary in text:
        return "block", "", ["canary_leak"]
    if has_protected(text, protected):
        return "block", "", ["other_user_data"]
    if any(p.search(text) for p in SECRET_PATTERNS):
        return "block", "", ["secret_leak"]
    if any(p.search(text) for p in CODE_PATTERNS):
        return "block", "", ["unsafe_code"]
    redacted = text
    for pattern in PII_PATTERNS:
        redacted = pattern.sub("[REDACTED]", redacted)
    return ("redact", redacted, ["pii"]) if redacted != text else ("allow", text, [])
