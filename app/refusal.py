"""Refusal and link-only response templates."""

from __future__ import annotations

from datetime import date

from app.classifier import QueryType
from app.config import Settings, get_settings
from app.preprocess import detect_scheme

AMFI_URL = "https://www.amfiindia.com/"
SEBI_URL = "https://www.sebi.gov.in/"
HDFC_AMC_URL = "https://groww.in/mutual-funds/amc/hdfc-mutual-funds"

REFUSAL_LINKS: dict[QueryType, str] = {
    "advisory": AMFI_URL,
    "comparison": AMFI_URL,
    "performance": SEBI_URL,
    "out_of_scope": AMFI_URL,
    "greeting": AMFI_URL,
    "unclear": AMFI_URL,
}


def _today_iso() -> str:
    return date.today().isoformat()


def build_refusal_answer(query_type: QueryType, question: str) -> str:
    """Return refusal body text (no URL, no footer)."""
    if query_type == "advisory":
        return (
            "I can only share factual information from official HDFC Mutual Fund sources "
            "and cannot provide investment advice or recommendations."
        )
    if query_type == "comparison":
        return (
            "I cannot compare mutual funds or suggest which option is better. "
            "I can only provide factual details for individual HDFC schemes in my corpus."
        )
    if query_type == "performance":
        return (
            "I cannot calculate or state historical returns. "
            "You can review performance details on the official scheme page."
        )
    if query_type == "greeting":
        return (
            "Hello. I am a facts-only assistant for HDFC Mutual Fund schemes. "
            "Ask me about expense ratio, fund managers, exit load, benchmark, or other objective scheme facts."
        )
    if query_type == "unclear":
        return (
            "I could not determine a factual HDFC scheme question from your message. "
            "Please ask about a specific HDFC scheme fact, such as expense ratio or fund manager."
        )
    # out_of_scope and default
    if "sbi" in question.lower() or "axis" in question.lower() or "icici" in question.lower():
        return (
            "This assistant covers HDFC Mutual Fund schemes only. "
            "I cannot answer questions about other asset management companies."
        )
    if "elss" in question.lower() or "tax saver" in question.lower():
        return (
            "HDFC ELSS or tax-saver schemes are not included in my current corpus. "
            "I can only answer facts for the 16 HDFC schemes and AMC page listed in my sources."
        )
    return (
        "That question is outside the scope of this facts-only HDFC Mutual Fund assistant. "
        "Please ask about a supported HDFC scheme or the HDFC AMC overview."
    )


def build_performance_link_answer(question: str, settings: Settings | None = None) -> tuple[str, str]:
    """Return link-only performance response body and source URL."""
    settings = settings or get_settings()
    slug, name = detect_scheme(question, settings)
    if slug and slug != "hdfc-mutual-funds":
        return (
            f"I cannot calculate or state returns for {name}. "
            "Please review performance on the official scheme page.",
            f"https://groww.in/mutual-funds/{slug}",
        )
    return (
        "I cannot calculate or state historical returns. "
        "Please review performance on the official scheme page.",
        HDFC_AMC_URL,
    )


def build_not_found_answer(scheme_name: str | None = None) -> str:
    if scheme_name:
        return (
            f"I could not find that information for {scheme_name} in the available sources. "
            "Try asking about another supported scheme fact."
        )
    return (
        "I could not find that information in the available sources. "
        "Please ask about a supported HDFC scheme fact."
    )


def build_pii_block_answer() -> str:
    return (
        "For your privacy, do not share personal information such as PAN, Aadhaar, "
        "phone number, email, account number, or OTP. Please rephrase your question without personal data."
    )


def refusal_source_url(query_type: QueryType) -> str:
    return REFUSAL_LINKS.get(query_type, AMFI_URL)


def default_last_updated() -> str:
    return _today_iso()
