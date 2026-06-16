"""Tests for response formatter (Phase 4)."""

from app.formatter import (
    append_footer,
    contains_advisory_language,
    count_sentences,
    format_response,
    truncate_to_max_sentences,
    validate_generated_answer,
)


def test_truncate_to_three_sentences() -> None:
    text = "One. Two. Three. Four. Five."
    result = truncate_to_max_sentences(text, 3)
    assert result == "One. Two. Three."


def test_count_sentences() -> None:
    assert count_sentences("First. Second! Third?") == 3


def test_strip_urls_from_answer_body() -> None:
    formatted = format_response(
        "The expense ratio is 0.11%. Source: https://groww.in/mutual-funds/hdfc-overnight-fund-direct-growth",
        "https://groww.in/mutual-funds/hdfc-overnight-fund-direct-growth",
        "2026-06-14",
        "answer",
    )
    assert "https://" not in formatted.answer.split("Last updated")[0]


def test_footer_appended() -> None:
    answer = append_footer("The expense ratio is 0.11%.", "2026-06-14")
    assert "Last updated from sources: 2026-06-14" in answer


def test_format_response_keeps_single_source_url_field() -> None:
    url = "https://groww.in/mutual-funds/hdfc-liquid-fund-direct-growth"
    formatted = format_response(
        "The exit load is Nil.",
        url,
        "2026-06-12",
        "answer",
    )
    assert formatted.source_url == url
    assert formatted.type == "answer"


def test_validate_rejects_advisory_language() -> None:
    ok, reason = validate_generated_answer("This is a good fund for parking money.")
    assert not ok
    assert reason == "advisory_language"


def test_validate_accepts_factual_answer() -> None:
    ok, reason = validate_generated_answer("The minimum SIP is ₹100.")
    assert ok
    assert reason == "ok"


def test_contains_advisory_language_detects_recommend() -> None:
    assert contains_advisory_language("I recommend this fund for short-term needs.")
