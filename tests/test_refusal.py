"""Tests for refusal handler (Phase 4)."""

from app.formatter import format_response
from app.refusal import (
    build_pii_block_answer,
    build_refusal_answer,
    build_performance_link_answer,
    refusal_source_url,
)


def test_advisory_refusal_mentions_no_advice() -> None:
    answer = build_refusal_answer("advisory", "Should I invest?")
    assert "investment advice" in answer.lower()


def test_comparison_refusal_mentions_no_compare() -> None:
    answer = build_refusal_answer("comparison", "Which is better?")
    assert "cannot compare" in answer.lower()


def test_out_of_scope_sbi_message() -> None:
    answer = build_refusal_answer("out_of_scope", "Tell me about SBI Bluechip Fund")
    assert "hdfc" in answer.lower()


def test_performance_link_only_uses_scheme_url() -> None:
    body, url = build_performance_link_answer(
        "What returns did HDFC Overnight Fund give last year?"
    )
    assert "return" in body.lower()
    assert "hdfc-overnight-fund-direct-growth" in url


def test_refusal_includes_educational_link() -> None:
    url = refusal_source_url("advisory")
    assert url.startswith("https://")


def test_pii_block_message_warns_user() -> None:
    answer = build_pii_block_answer()
    assert "privacy" in answer.lower()
    assert "pan" in answer.lower()


def test_refusal_formatted_with_footer() -> None:
    formatted = format_response(
        build_refusal_answer("advisory", "Should I invest?"),
        refusal_source_url("advisory"),
        "2026-06-14",
        "refusal",
    )
    assert "Last updated from sources: 2026-06-14" in formatted.answer
    assert formatted.source_url == refusal_source_url("advisory")
