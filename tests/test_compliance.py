"""Shared compliance assertion helpers for Phase 7 tests."""

from __future__ import annotations

from app.formatter import format_response
from app.refusal import build_refusal_answer, refusal_source_url
from tests.compliance_helpers import assert_facts_only_answer, assert_refusal_response


def test_assert_facts_only_answer_accepts_valid_response() -> None:
    formatted = format_response(
        "The expense ratio is 0.11%.",
        "https://groww.in/mutual-funds/hdfc-overnight-fund-direct-growth",
        "2026-06-14",
        "answer",
    )
    assert_facts_only_answer(formatted.answer, formatted.source_url)


def test_assert_refusal_response_accepts_advisory_refusal() -> None:
    formatted = format_response(
        build_refusal_answer("advisory", "Should I invest?"),
        refusal_source_url("advisory"),
        "2026-06-14",
        "refusal",
    )
    assert_refusal_response(formatted.answer, formatted.source_url)

