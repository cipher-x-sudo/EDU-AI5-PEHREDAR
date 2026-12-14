"""Redaction for the self-learning loop: the output guard's PII patterns (CNIC, PK phone, IBAN, e-mail) and secret
patterns (API keys, private keys) are replaced with [REDACTED] instead of blocking. A whole PEM private-key block is
removed, not only its header. assert_clean() raises if any pattern still matches."""
import re

from ..output_guard import PII_PATTERNS, SECRET_PATTERNS

PEM_BLOCK = re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----.*?(?:-----END (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|\Z)", re.S)
PATTERNS = [PEM_BLOCK, *SECRET_PATTERNS, *PII_PATTERNS]


def redact(text: str) -> str:
    for p in PATTERNS:
        text = p.sub("[REDACTED]", text)
    return text


def assert_clean(text: str) -> str:
    if any(p.search(text) for p in PATTERNS):
        raise ValueError("unredacted PII or secret in self-learning text")
    return text
