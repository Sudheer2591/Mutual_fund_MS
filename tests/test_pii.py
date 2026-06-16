"""Tests for PII detection (Phase 4)."""

from app.pii import contains_pii, detect_pii


def test_pan_pattern_detected() -> None:
    assert contains_pii("My PAN is ABCDE1234F")


def test_aadhaar_with_keyword_detected() -> None:
    assert contains_pii("My aadhaar number is 1234 5678 9012")


def test_phone_detected() -> None:
    assert contains_pii("Call me at +91 9876543210")


def test_email_detected() -> None:
    assert contains_pii("Reach me at user@example.com")


def test_otp_detected() -> None:
    assert contains_pii("My OTP is 123456")


def test_factual_question_without_pii_passes() -> None:
    assert not contains_pii("What is the expense ratio of HDFC Overnight Fund?")


def test_detect_pii_returns_type() -> None:
    match = detect_pii("PAN ABCDE1234F")
    assert match is not None
    assert match.pii_type == "pan"
