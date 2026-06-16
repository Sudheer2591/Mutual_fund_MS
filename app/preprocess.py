"""Query preprocessing — scheme normalization, aliases, and section intent."""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from app.config import Settings, get_settings
from ingestion.models import SectionType

# Keyword aliases expanded in the normalized query for better embedding match.
QUERY_ALIASES: dict[str, str] = {
    r"\bter\b": "expense ratio",
    r"\bmin(?:imum)?\s+sip\b": "minimum sip",
    r"\bmin(?:imum)?\s+lumpsum\b": "minimum lumpsum",
    r"\bminimum\s+(?:amount|investment)\s+(?:to\s+)?invest\s+in\b": "minimum investment",
    r"\bwho\s+manages\b": "fund manager",
    r"\bfund\s+manager\b": "fund manager",
    r"\bmanages\b": "fund manager",
    r"\bexit\s+fee\b": "exit load",
    r"\brisk\s+level\b": "riskometer",
}

# Section intent patterns (first match wins).
SECTION_INTENT_PATTERNS: list[tuple[str, SectionType]] = [
    (r"fund\s+manager|who\s+manages|manages|manager|tenure|education|experience|other\s+(?:funds|schemes)", "fund_management"),
    (r"expense\s+ratio|ter\b|\bnav\b|\baum\b|minimum\s+sip|min(?:imum)?\s+sip|lumpsum|minimum\s+investment|fund\s+size", "scheme_details"),
    (r"exit\s+load|stamp\s+duty|tax\s+implication|tax\b", "exit_load_tax"),
    (r"benchmark|riskometer|risk\s+level", "benchmark_risk"),
    (r"\bholdings\b|portfolio|top\s+holdings", "holdings"),
    (r"\bamc\b|asset\s+management|incorporation|total\s+aum|rank", "amc_overview"),
]

# Extra aliases for scheme slug resolution (slug -> additional match phrases).
SCHEME_ALIASES: dict[str, list[str]] = {
    "hdfc-equity-fund-direct-growth": [
        "flexi cap",
        "hdfc flexi cap",
        "hdfc equity fund",
    ],
    "hdfc-i-come-fund-direct-growth": [
        "income fund",
        "hdfc income",
    ],
    "hdfc-monthly-i-come-plan-long-term-plan-direct-growth": [
        "monthly income plan",
        "mip",
    ],
    "hdfc-nifty-smallcap-250-index-fund-direct-growth": [
        "nifty smallcap 250",
        "smallcap 250 index",
    ],
    "hdfc-mutual-funds": [
        "hdfc amc",
        "hdfc mutual fund overview",
        "hdfc asset management",
    ],
}


@dataclass(frozen=True)
class SchemeCandidate:
    slug: str
    name: str
    phrases: tuple[str, ...]


@dataclass
class PreprocessedQuery:
    """Normalized query with optional scheme filter and section hint."""

    original: str
    normalized: str
    scheme_slug: str | None = None
    scheme_name: str | None = None
    section_hint: SectionType | None = None


def normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip())


def normalize_query_text(text: str) -> str:
    """Lowercase, collapse whitespace, and expand common aliases."""
    normalized = normalize_whitespace(text).lower()
    for pattern, replacement in QUERY_ALIASES.items():
        normalized = re.sub(pattern, replacement, normalized, flags=re.IGNORECASE)
    return normalize_whitespace(normalized)


def _phrase_variants(name: str, slug: str) -> list[str]:
    """Build match phrases for a corpus scheme entry."""
    phrases = [name.lower()]
    without_plan = re.sub(
        r"\s+direct\s+(?:plan\s+)?growth\s*$",
        "",
        name,
        flags=re.IGNORECASE,
    ).strip()
    if without_plan.lower() != name.lower():
        phrases.append(without_plan.lower())

    without_fund = re.sub(r"\s+fund\b", "", without_plan, flags=re.IGNORECASE).strip()
    if without_fund.lower() not in {name.lower(), without_plan.lower()}:
        phrases.append(without_fund.lower())

    slug_text = slug.replace("hdfc-", "").replace("-direct-growth", "").replace("-", " ")
    phrases.append(slug_text)

    for alias in SCHEME_ALIASES.get(slug, []):
        phrases.append(alias.lower())

    # Deduplicate while preserving order.
    seen: set[str] = set()
    unique: list[str] = []
    for phrase in phrases:
        phrase = normalize_whitespace(phrase)
        if phrase and phrase not in seen:
            seen.add(phrase)
            unique.append(phrase)
    return unique


@lru_cache(maxsize=4)
def _load_scheme_candidates(corpus_urls_path: str) -> tuple[SchemeCandidate, ...]:
    import json
    from pathlib import Path

    with Path(corpus_urls_path).open(encoding="utf-8") as handle:
        manifest = json.load(handle)

    candidates: list[SchemeCandidate] = []
    for entry in manifest.get("entries", []):
        slug = entry["slug"]
        name = entry["name"]
        phrases = _phrase_variants(name, slug)
        candidates.append(SchemeCandidate(slug=slug, name=name, phrases=tuple(phrases)))

    # Longest phrases first to prefer specific scheme matches.
    candidates.sort(key=lambda item: max(len(p) for p in item.phrases), reverse=True)
    return tuple(candidates)


def detect_scheme(query: str, settings: Settings | None = None) -> tuple[str | None, str | None]:
    """Return (slug, canonical_name) if a corpus scheme is mentioned in the query."""
    settings = settings or get_settings()
    normalized = normalize_query_text(query)
    candidates = _load_scheme_candidates(str(settings.corpus_urls_path))

    best_slug: str | None = None
    best_name: str | None = None
    best_len = 0

    for candidate in candidates:
        for phrase in candidate.phrases:
            if len(phrase) < 4:
                continue
            if phrase in normalized and len(phrase) > best_len:
                best_slug = candidate.slug
                best_name = candidate.name
                best_len = len(phrase)

    return best_slug, best_name


def detect_section_hint(query: str) -> SectionType | None:
    """Infer target corpus section from query wording."""
    normalized = normalize_query_text(query)
    for pattern, section in SECTION_INTENT_PATTERNS:
        if re.search(pattern, normalized, flags=re.IGNORECASE):
            return section
    return None


def preprocess_query(
    query: str,
    settings: Settings | None = None,
) -> PreprocessedQuery:
    """Normalize a user question and extract retrieval hints."""
    settings = settings or get_settings()
    original = normalize_whitespace(query)
    normalized = normalize_query_text(original)
    scheme_slug, scheme_name = detect_scheme(original, settings)
    section_hint = detect_section_hint(original)

    return PreprocessedQuery(
        original=original,
        normalized=normalized,
        scheme_slug=scheme_slug,
        scheme_name=scheme_name,
        section_hint=section_hint,
    )
