"""Shared compliance assertion helpers for Phase 7 tests."""

from __future__ import annotations

import re

from app.formatter import FOOTER_PREFIX, contains_advisory_language, count_sentences

URL_IN_BODY = re.compile(r"https?://\S+", re.IGNORECASE)


def assert_facts_only_answer(answer: str, source_url: str, *, max_sentences: int = 3) -> None:
    """Validate the facts-only response contract."""
    body, _, footer = answer.partition(FOOTER_PREFIX)
    body = body.strip()

    assert body, "Answer body is empty"
    assert count_sentences(body) <= max_sentences, f"Answer exceeds {max_sentences} sentences"
    assert not URL_IN_BODY.search(body), "Answer body must not contain URLs"
    assert not contains_advisory_language(body), "Answer contains advisory language"
    assert source_url.startswith("https://"), "source_url must be HTTPS"
    assert footer.strip(), "Footer date missing"


def assert_refusal_response(answer: str, source_url: str) -> None:
    """Validate refusal shape."""
    lowered = answer.lower()
    assert FOOTER_PREFIX in answer
    assert source_url.startswith("https://")
    assert (
        "investment advice" in lowered
        or "cannot compare" in lowered
        or "outside" in lowered
        or "cannot provide" in lowered
        or "personal" in lowered
    )
