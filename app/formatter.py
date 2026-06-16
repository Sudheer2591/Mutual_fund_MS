"""Response formatting and post-generation validation."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from app.config import Settings, get_settings
from app.refusal import default_last_updated

ResponseType = Literal["answer", "refusal", "pii_block", "not_found", "error"]

FOOTER_PREFIX = "Last updated from sources:"

ADVISORY_LANGUAGE_PATTERNS: list[str] = [
    r"\byou should\b",
    r"\bi recommend\b",
    r"\bi suggest\b",
    r"\bgood (?:fund|choice|option)\b",
    r"\bbest (?:fund|choice|option)\b",
    r"\bis a safe\b",
    r"\bworth investing\b",
    r"\bgo for\b",
    r"\bbuy this\b",
    r"\bsell this\b",
]

URL_PATTERN = re.compile(r"https?://\S+", re.IGNORECASE)
SENTENCE_SPLIT_PATTERN = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class FormattedResponse:
    answer: str
    source_url: str
    last_updated: str
    type: ResponseType


def load_footer_date(chunk_dates: list[str], fallback: str | None = None) -> str:
    """Pick the latest ISO date from retrieved chunk metadata."""
    valid = [value for value in chunk_dates if value]
    if not valid:
        return fallback or default_last_updated()
    return max(valid)


def strip_urls(text: str) -> str:
    return URL_PATTERN.sub("", text).strip()


def count_sentences(text: str) -> int:
    cleaned = strip_urls(text).strip()
    if not cleaned:
        return 0
    parts = [part.strip() for part in SENTENCE_SPLIT_PATTERN.split(cleaned) if part.strip()]
    return len(parts)


def truncate_to_max_sentences(text: str, max_sentences: int) -> str:
    cleaned = strip_urls(text).strip()
    if not cleaned:
        return ""
    parts = [part.strip() for part in SENTENCE_SPLIT_PATTERN.split(cleaned) if part.strip()]
    if len(parts) <= max_sentences:
        return " ".join(parts)
    return " ".join(parts[:max_sentences])


def contains_advisory_language(text: str) -> bool:
    lowered = text.lower()
    return any(re.search(pattern, lowered) for pattern in ADVISORY_LANGUAGE_PATTERNS)


def append_footer(answer: str, last_updated: str) -> str:
    footer = f"{FOOTER_PREFIX} {last_updated}"
    if FOOTER_PREFIX in answer:
        return answer
    return f"{answer.rstrip()}\n\n{footer}"


def format_response(
    answer: str,
    source_url: str,
    last_updated: str,
    response_type: ResponseType,
    settings: Settings | None = None,
) -> FormattedResponse:
    """Enforce the response contract for answers and refusals."""
    settings = settings or get_settings()
    body = strip_urls(answer.strip())

    if response_type == "answer":
        body = truncate_to_max_sentences(body, settings.max_sentences)

    body = append_footer(body, last_updated)
    return FormattedResponse(
        answer=body,
        source_url=source_url,
        last_updated=last_updated,
        type=response_type,
    )


def validate_generated_answer(
    draft: str,
    settings: Settings | None = None,
) -> tuple[bool, str]:
    """Validate LLM output before formatting. Returns (ok, reason)."""
    settings = settings or get_settings()
    if not draft.strip():
        return False, "empty_response"
    if contains_advisory_language(draft):
        return False, "advisory_language"
    if count_sentences(draft) > settings.max_sentences:
        return False, "too_many_sentences"
    if URL_PATTERN.search(draft):
        return False, "contains_url"
    return True, "ok"
