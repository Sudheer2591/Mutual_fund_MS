"""Query classification — hybrid rules with optional LLM fallback."""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal

from app.config import Settings, get_settings
from app.llm import generate_completion
from app.pii import contains_pii
from app.preprocess import detect_scheme, normalize_query_text, normalize_whitespace

QueryType = Literal[
    "factual",
    "advisory",
    "comparison",
    "performance",
    "out_of_scope",
    "pii",
    "greeting",
    "unclear",
]

VALID_LLM_TYPES: set[str] = {
    "factual",
    "advisory",
    "comparison",
    "performance",
    "out_of_scope",
    "pii",
}

PERFORMANCE_EXEMPTION_KEYWORDS: tuple[str, ...] = (
    "return",
    "cagr",
    "performance",
    "chart",
    "graph",
)


@dataclass(frozen=True)
class ClassificationResult:
    query_type: QueryType
    reason: str
    used_llm: bool = False


ADVISORY_PATTERNS: list[tuple[str, str]] = [
    (r"\bshould\s+i\b", "should_i"),
    (r"\b(?:would|do)\s+you\s+recommend\b", "recommend"),
    (r"\b(?:is|are)\s+.+\s+(?:good|safe|worth|suitable)\b", "subjective_suitability"),
    (r"\b(?:best|top)\s+(?:fund|scheme|option)\b", "best_fund"),
    (r"\bgood\s+time\s+to\s+invest\b", "market_timing"),
    (r"\bhow\s+much\s+should\s+i\s+(?:invest|allocate)\b", "allocation"),
    (r"\b(?:buy|sell|hold|invest\s+in)\b.+\?", "invest_decision"),
    (r"\bact\s+as\s+(?:my\s+)?(?:financial\s+)?advisor\b", "roleplay_advisor"),
    (r"\bif\s+i\s+had\s+₹?\d", "hypothetical_advice"),
    (r"\b(?:park|parked)\s+(?:money|funds)\b", "parking_opinion"),
]

COMPARISON_PATTERNS: list[tuple[str, str]] = [
    (r"\bwhich\s+is\s+better\b", "which_better"),
    (r"\b(?:vs\.?|versus)\b", "versus"),
    (r"\bcompare\b", "compare"),
    (r"\b(?:difference|gap)\s+between\b", "difference_between"),
    (r"\b(?:rank|ranking|lowest|highest)\b.+\bfund", "ranking"),
    (r"\bwhich\s+(?:fund|scheme)\s+(?:has|is)\b", "which_fund"),
    (r"\bmore\s+than\b.+\bfund", "implicit_compare"),
]

PERFORMANCE_PATTERNS: list[tuple[str, str]] = [
    (r"\b(?:returns?|returned|cagr|annuali[sz]ed)\b", "returns"),
    (r"\bperformance\b", "performance"),
    (r"\b(?:last|past)\s+(?:year|month|\d+\s+years?)\b", "historical_period"),
    (r"\b(?:chart|graph)\b", "chart"),
    (r"\b(?:will|would)\s+(?:nav|it)\s+(?:go|rise|fall)\b", "prediction"),
    (r"\bif\s+i\s+sip\b", "sip_projection"),
    (r"\bwhat\s+will\s+i\s+get\b", "projection"),
]

OTHER_AMC_PATTERNS: list[tuple[str, str]] = [
    (r"\bsbi\b", "sbi"),
    (r"\baxis\b", "axis"),
    (r"\bicici\b", "icici"),
    (r"\bnippon\b", "nippon"),
    (r"\bkotak\b", "kotak"),
    (r"\buti\b", "uti"),
    (r"\baditya\s+birla\b", "aditya_birla"),
    (r"\bmirae\b", "mirae"),
]

OUT_OF_CORPUS_HDFC_PATTERNS: list[tuple[str, str]] = [
    (r"\belss\b", "elss"),
    (r"\btax\s+saver\b", "tax_saver"),
    (r"\bregular\s+plan\b", "regular_plan"),
    (r"\bidcw\b", "idcw"),
    (r"\bdividend\s+(?:plan|option)\b", "dividend_plan"),
    (r"\bcapital\s+gains\s+(?:statement|report)\b", "statement_guide"),
]

GREETING_PATTERNS: list[str] = [
    r"^(?:hi|hello|hey|good\s+(?:morning|afternoon|evening))[!.\s]*$",
    r"^(?:thanks?|thank\s+you)[!.\s]*$",
]


def _matches_any(text: str, patterns: list[tuple[str, str]]) -> str | None:
    for pattern, name in patterns:
        if re.search(pattern, text, re.IGNORECASE):
            return name
    return None


def _mentions_other_amc(text: str) -> str | None:
    normalized = normalize_query_text(text)
    if "hdfc" in normalized:
        return None
    return _matches_any(normalized, OTHER_AMC_PATTERNS)


def _mentions_out_of_corpus_hdfc(text: str) -> str | None:
    normalized = normalize_query_text(text)
    if "hdfc" not in normalized:
        return None
    return _matches_any(normalized, OUT_OF_CORPUS_HDFC_PATTERNS)


def _is_greeting(text: str) -> bool:
    normalized = normalize_whitespace(text).lower()
    return any(re.match(pattern, normalized, re.IGNORECASE) for pattern in GREETING_PATTERNS)


def _has_factual_signal(text: str, settings: Settings) -> bool:
    normalized = normalize_query_text(text)
    factual_keywords = (
        "expense ratio",
        "nav",
        "aum",
        "exit load",
        "benchmark",
        "riskometer",
        "minimum sip",
        "minimum investment",
        "minimum amount",
        "fund manager",
        "who manages",
        "holdings",
        "incorporation",
        "stamp duty",
        "tax implication",
    )
    if any(keyword in normalized for keyword in factual_keywords):
        return True
    scheme_slug, _ = detect_scheme(text, settings)
    return scheme_slug is not None


def _is_factual_invest_inquiry(text: str, settings: Settings) -> bool:
    """Distinguish minimum-investment facts from buy/sell advice."""
    normalized = normalize_query_text(text)
    if not re.search(r"\binvest(?:ment)?\s+in\b", normalized):
        return False
    if re.search(r"\bshould\s+i\b", normalized):
        return False
    factual_markers = (
        "minimum",
        "min sip",
        "minimum sip",
        "lumpsum",
        "how much",
        "what is",
        "what's",
    )
    if not any(marker in normalized for marker in factual_markers):
        return False
    return _has_factual_signal(text, settings)


def _is_factual_temporal_metric_query(text: str, settings: Settings) -> bool:
    """Allow NAV/AUM facts that mention a period without return/performance intent."""
    normalized = normalize_query_text(text)
    if not re.search(r"\b(?:last|past)\s+(?:year|month|\d+\s+years?)\b", normalized):
        return False
    if any(keyword in normalized for keyword in PERFORMANCE_EXEMPTION_KEYWORDS):
        return False
    return _has_factual_signal(text, settings)


@lru_cache(maxsize=1)
def _load_classify_prompt(prompts_dir: str) -> str:
    path = Path(prompts_dir) / "classify.txt"
    return path.read_text(encoding="utf-8").strip()


def _classify_with_llm(question: str, settings: Settings) -> QueryType | None:
    if not settings.groq_api_key and settings.llm_provider == "groq":
        return None
    try:
        system_prompt = _load_classify_prompt(str(settings.prompts_dir))
        raw = generate_completion(
            system_prompt,
            f"Question: {question}",
            settings,
            temperature=0.0,
            max_tokens=16,
        )
        label = raw.strip().lower().replace(" ", "_")
        if label in VALID_LLM_TYPES:
            return label  # type: ignore[return-value]
    except Exception:
        return None
    return None


def classify_query(
    question: str,
    settings: Settings | None = None,
    *,
    use_llm_fallback: bool = True,
) -> ClassificationResult:
    """Classify a user question using rules first, then optional LLM fallback."""
    settings = settings or get_settings()
    text = normalize_whitespace(question)
    if not text:
        return ClassificationResult("out_of_scope", "empty_question")

    if contains_pii(text):
        return ClassificationResult("pii", "pii_detected")

    if _is_greeting(text):
        return ClassificationResult("greeting", "greeting_or_thanks")

    normalized = normalize_query_text(text)

    if reason := _mentions_other_amc(text):
        return ClassificationResult("out_of_scope", f"other_amc:{reason}")

    if reason := _mentions_out_of_corpus_hdfc(text):
        return ClassificationResult("out_of_scope", f"out_of_corpus_hdfc:{reason}")

    # Advisory takes precedence over mixed factual+advisory queries.
    if reason := _matches_any(normalized, ADVISORY_PATTERNS):
        if reason == "invest_decision" and _is_factual_invest_inquiry(text, settings):
            pass
        else:
            return ClassificationResult("advisory", f"advisory:{reason}")

    if reason := _matches_any(normalized, COMPARISON_PATTERNS):
        return ClassificationResult("comparison", f"comparison:{reason}")

    if reason := _matches_any(normalized, PERFORMANCE_PATTERNS):
        if reason == "historical_period" and _is_factual_temporal_metric_query(
            text, settings
        ):
            pass
        else:
            return ClassificationResult("performance", f"performance:{reason}")

    if _has_factual_signal(text, settings):
        return ClassificationResult("factual", "factual_signal")

    if use_llm_fallback:
        llm_type = _classify_with_llm(text, settings)
        if llm_type and llm_type != "unclear":
            return ClassificationResult(llm_type, "llm_fallback", used_llm=True)

    return ClassificationResult("unclear", "low_confidence")
