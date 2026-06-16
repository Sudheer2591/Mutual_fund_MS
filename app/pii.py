"""PII detection — block sensitive data before processing."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

PiiType = Literal["pan", "aadhaar", "phone", "email", "account", "otp"]


@dataclass(frozen=True)
class PiiMatch:
    pii_type: PiiType
    pattern_name: str


PII_PATTERNS: list[tuple[PiiType, str, str]] = [
    ("pan", "pan", r"\b[A-Z]{5}[0-9]{4}[A-Z]\b"),
    ("aadhaar", "aadhaar_spaced", r"\b\d{4}\s\d{4}\s\d{4}\b"),
    ("aadhaar", "aadhaar_plain", r"\b\d{12}\b"),
    ("phone", "phone_india", r"(?:\+91[\s-]?|0)?[6-9]\d{9}\b"),
    ("phone", "phone_intl", r"\+\d{1,3}[\s-]?\d{6,14}\b"),
    (
        "email",
        "email",
        r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b",
    ),
    ("account", "account_number", r"\b(?:folio|account)\s*(?:no\.?|number)?\s*[:#]?\s*\d{6,}\b"),
    ("account", "long_digits", r"\b\d{10,16}\b"),
    ("otp", "otp", r"\b(?:otp|one[- ]time password)\s*(?:is|:)?\s*\d{4,8}\b"),
]

# Avoid false positives on short numeric facts in fund questions.
OTP_CONTEXT = re.compile(r"\botp\b", re.IGNORECASE)
ACCOUNT_CONTEXT = re.compile(r"\b(?:folio|account)\b", re.IGNORECASE)


def detect_pii(text: str) -> PiiMatch | None:
    """Return the first PII match found in text, or None."""
    for pii_type, pattern_name, pattern in PII_PATTERNS:
        if pii_type == "aadhaar" and pattern_name == "aadhaar_plain":
            # 12-digit plain numbers are noisy; require aadhaar keyword nearby.
            if not re.search(r"\baadhaar\b", text, re.IGNORECASE):
                continue
        if pii_type == "account" and pattern_name == "long_digits":
            if not ACCOUNT_CONTEXT.search(text):
                continue
        if pii_type == "otp" and pattern_name == "otp":
            if not OTP_CONTEXT.search(text):
                continue
        if re.search(pattern, text, re.IGNORECASE):
            return PiiMatch(pii_type=pii_type, pattern_name=pattern_name)
    return None


def contains_pii(text: str) -> bool:
    return detect_pii(text) is not None
