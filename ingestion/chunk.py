"""Section-aware chunking for parsed Groww corpus data."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ingestion.models import Chunk, CorpusEntry, SectionType

MONTH_MAP = {
    "jan": 1,
    "feb": 2,
    "mar": 3,
    "apr": 4,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "aug": 8,
    "sep": 9,
    "oct": 10,
    "nov": 11,
    "dec": 12,
}


def _today_iso() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def parse_nav_date(nav_date: str | None) -> str:
    """Convert Groww nav_date like '14-Jun-2026' to ISO date."""
    if not nav_date:
        return _today_iso()
    match = re.match(r"(\d{1,2})-([A-Za-z]{3})-(\d{4})", nav_date.strip())
    if not match:
        return _today_iso()
    day, month_text, year = match.groups()
    month = MONTH_MAP.get(month_text.lower())
    if not month:
        return _today_iso()
    return f"{year}-{month:02d}-{int(day):02d}"


def parse_iso_date(value: str | None) -> str:
    """Convert ISO datetime string to date."""
    if not value:
        return _today_iso()
    try:
        normalized = value.replace("Z", "+00:00")
        return datetime.fromisoformat(normalized).date().isoformat()
    except ValueError:
        return _today_iso()


def format_currency_cr(value: Any) -> str:
    if value is None:
        return "Not available"
    try:
        return f"₹{float(value):,.2f} Cr"
    except (TypeError, ValueError):
        return str(value)


def format_rupees(value: Any) -> str:
    if value is None:
        return "Not available"
    try:
        amount = float(value)
        if amount.is_integer():
            return f"₹{int(amount)}"
        return f"₹{amount:,.2f}"
    except (TypeError, ValueError):
        return str(value)


def build_scheme_details_chunk(
    entry: CorpusEntry,
    parsed: dict[str, Any],
    last_updated: str,
    chunk_index: int,
) -> Chunk:
    lines = [
        f"Scheme: {parsed.get('scheme_name') or entry.name}",
        f"Category: {parsed.get('category')} / {parsed.get('sub_category')}",
        f"NAV ({parsed.get('nav_date', 'latest')}): {format_rupees(parsed.get('nav'))}",
        f"Fund size (AUM): {format_currency_cr(parsed.get('aum'))}",
        f"Expense ratio: {parsed.get('expense_ratio')}%"
        if parsed.get("expense_ratio") is not None
        else "Expense ratio: Not available",
        f"Minimum first investment: {format_rupees(parsed.get('min_investment_amount'))}",
        f"Minimum additional investment: {format_rupees(parsed.get('mini_additional_investment'))}",
        f"Minimum SIP: {format_rupees(parsed.get('min_sip_investment'))}",
        f"Groww rating: {parsed.get('groww_rating')}"
        if parsed.get("groww_rating") is not None
        else "Groww rating: Not available",
    ]
    if parsed.get("investment_objective"):
        lines.append(f"Investment objective: {parsed['investment_objective']}")
    if parsed.get("lock_in"):
        lines.append(f"Lock-in period: {parsed['lock_in']}")

    return Chunk(
        doc_id=entry.slug,
        source_url=entry.url,
        scheme_name=parsed.get("scheme_name") or entry.name,
        amc=parsed.get("fund_house") or "HDFC Mutual Fund",
        category=parsed.get("category") or entry.category,
        sub_category=parsed.get("sub_category") or entry.sub_category,
        section="scheme_details",
        content="\n".join(lines),
        last_updated=last_updated,
        chunk_index=chunk_index,
    )


def build_exit_load_tax_chunk(
    entry: CorpusEntry,
    parsed: dict[str, Any],
    last_updated: str,
    chunk_index: int,
) -> Chunk | None:
    if not any(
        parsed.get(key)
        for key in ("exit_load", "stamp_duty", "tax_implication")
    ):
        return None

    lines = [f"Scheme: {parsed.get('scheme_name') or entry.name}"]
    lines.append(f"Exit load: {parsed.get('exit_load') or 'Not available'}")
    lines.append(f"Stamp duty: {parsed.get('stamp_duty') or 'Not available'}")
    lines.append(
        f"Tax implication: {parsed.get('tax_implication') or 'Not available'}"
    )

    return Chunk(
        doc_id=entry.slug,
        source_url=entry.url,
        scheme_name=parsed.get("scheme_name") or entry.name,
        amc=parsed.get("fund_house") or "HDFC Mutual Fund",
        category=parsed.get("category") or entry.category,
        sub_category=parsed.get("sub_category") or entry.sub_category,
        section="exit_load_tax",
        content="\n".join(lines),
        last_updated=last_updated,
        chunk_index=chunk_index,
    )


def build_benchmark_risk_chunk(
    entry: CorpusEntry,
    parsed: dict[str, Any],
    last_updated: str,
    chunk_index: int,
) -> Chunk | None:
    if not any(parsed.get(key) for key in ("benchmark", "risk")):
        return None

    lines = [
        f"Scheme: {parsed.get('scheme_name') or entry.name}",
        f"Benchmark: {parsed.get('benchmark') or 'Not available'}",
        f"Riskometer: {parsed.get('risk') or 'Not available'}",
    ]

    return Chunk(
        doc_id=entry.slug,
        source_url=entry.url,
        scheme_name=parsed.get("scheme_name") or entry.name,
        amc=parsed.get("fund_house") or "HDFC Mutual Fund",
        category=parsed.get("category") or entry.category,
        sub_category=parsed.get("sub_category") or entry.sub_category,
        section="benchmark_risk",
        content="\n".join(lines),
        last_updated=last_updated,
        chunk_index=chunk_index,
    )


def build_fund_management_chunks(
    entry: CorpusEntry,
    parsed: dict[str, Any],
    last_updated: str,
    start_index: int,
) -> list[Chunk]:
    chunks: list[Chunk] = []
    managers = parsed.get("fund_manager_details") or []

    for offset, manager in enumerate(managers):
        funds_managed = manager.get("funds_managed") or []
        managed_names = [item.get("scheme_name") for item in funds_managed if item.get("scheme_name")]
        tenure_start = parse_iso_date(manager.get("date_from"))

        lines = [
            f"Scheme: {parsed.get('scheme_name') or entry.name}",
            f"Fund manager: {manager.get('person_name') or 'Not available'}",
            f"Tenure: {tenure_start} – Present",
            f"Education: {manager.get('education') or 'Not available'}",
            f"Experience: {manager.get('experience') or 'Not available'}",
        ]
        if managed_names:
            lines.append(
                "Other schemes managed: " + "; ".join(managed_names[:15])
                + ("; ..." if len(managed_names) > 15 else "")
            )

        chunks.append(
            Chunk(
                doc_id=entry.slug,
                source_url=entry.url,
                scheme_name=parsed.get("scheme_name") or entry.name,
                amc=parsed.get("fund_house") or "HDFC Mutual Fund",
                category=parsed.get("category") or entry.category,
                sub_category=parsed.get("sub_category") or entry.sub_category,
                section="fund_management",
                content="\n".join(lines),
                last_updated=last_updated,
                chunk_index=start_index + offset,
            )
        )

    return chunks


def build_holdings_chunk(
    entry: CorpusEntry,
    parsed: dict[str, Any],
    last_updated: str,
    chunk_index: int,
) -> Chunk | None:
    holdings = parsed.get("holdings") or []
    if not holdings:
        return None

    lines = [f"Scheme: {parsed.get('scheme_name') or entry.name}", "Top holdings:"]
    for holding in holdings[:12]:
        name = holding.get("company_name") or "Unknown"
        sector = holding.get("sector_name") or "Unspecified"
        instrument = holding.get("instrument_name") or ""
        assets = holding.get("corpus_per")
        asset_text = f"{assets}%" if assets is not None else "N/A"
        lines.append(f"- {name} ({sector}, {instrument}): {asset_text}")

    return Chunk(
        doc_id=entry.slug,
        source_url=entry.url,
        scheme_name=parsed.get("scheme_name") or entry.name,
        amc=parsed.get("fund_house") or "HDFC Mutual Fund",
        category=parsed.get("category") or entry.category,
        sub_category=parsed.get("sub_category") or entry.sub_category,
        section="holdings",
        content="\n".join(lines),
        last_updated=last_updated,
        chunk_index=chunk_index,
    )


def build_amc_overview_chunk(
    entry: CorpusEntry,
    parsed: dict[str, Any],
    last_updated: str,
    chunk_index: int,
) -> Chunk:
    lines = [
        f"AMC: {parsed.get('fund_house') or entry.name}",
        f"Total AUM: {format_currency_cr(parsed.get('total_aum'))}",
        f"Rank (total assets): #{parsed.get('rank')}" if parsed.get("rank") else "Rank: Not available",
        f"Incorporation date: {parse_iso_date(parsed.get('incorporation_date'))}",
        f"Number of schemes: {parsed.get('scheme_count') or 'Not available'}",
        f"CEO: {parsed.get('ceo') or 'Not available'}",
        f"CIO: {parsed.get('cio') or 'Not available'}",
        f"Address: {parsed.get('address') or 'Not available'}",
    ]
    if parsed.get("overview_text"):
        lines.append(f"Overview: {parsed['overview_text']}")

    return Chunk(
        doc_id=entry.slug,
        source_url=entry.url,
        scheme_name=entry.name,
        amc=parsed.get("fund_house") or "HDFC Mutual Fund",
        category=entry.category,
        sub_category=entry.sub_category,
        section="amc_overview",
        content="\n".join(lines),
        last_updated=last_updated,
        chunk_index=chunk_index,
    )


def build_chunks(entry: CorpusEntry, parsed: dict[str, Any]) -> list[Chunk]:
    """Build section-aware chunks from parsed page data."""
    if parsed.get("page_type") == "amc":
        last_updated = _today_iso()
        return [build_amc_overview_chunk(entry, parsed, last_updated, 0)]

    last_updated = parse_nav_date(parsed.get("nav_date"))
    chunks: list[Chunk] = []
    index = 0

    chunks.append(build_scheme_details_chunk(entry, parsed, last_updated, index))
    index += 1

    exit_chunk = build_exit_load_tax_chunk(entry, parsed, last_updated, index)
    if exit_chunk:
        chunks.append(exit_chunk)
        index += 1

    benchmark_chunk = build_benchmark_risk_chunk(entry, parsed, last_updated, index)
    if benchmark_chunk:
        chunks.append(benchmark_chunk)
        index += 1

    manager_chunks = build_fund_management_chunks(entry, parsed, last_updated, index)
    chunks.extend(manager_chunks)
    index += len(manager_chunks)

    holdings_chunk = build_holdings_chunk(entry, parsed, last_updated, index)
    if holdings_chunk:
        chunks.append(holdings_chunk)

    return chunks


def save_processed_chunks(processed_dir: Path, slug: str, chunks: list[Chunk]) -> Path:
    """Save chunks for a document to data/processed/."""
    processed_dir.mkdir(parents=True, exist_ok=True)
    path = processed_dir / f"{slug}.json"
    payload = {
        "slug": slug,
        "chunk_count": len(chunks),
        "sections": sorted({chunk.section for chunk in chunks}),
        "chunks": [chunk.to_dict() for chunk in chunks],
    }
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)
    return path


def load_processed_chunks(processed_dir: Path, slug: str) -> list[Chunk]:
    """Load processed chunks for a slug."""
    path = processed_dir / f"{slug}.json"
    if not path.is_file():
        return []
    with path.open(encoding="utf-8") as handle:
        payload = json.load(handle)
    return [Chunk(**item) for item in payload.get("chunks", [])]


def load_all_processed_chunks(processed_dir: Path) -> list[Chunk]:
    """Load all chunk files from processed directory."""
    all_chunks: list[Chunk] = []
    for path in sorted(processed_dir.glob("*.json")):
        with path.open(encoding="utf-8") as handle:
            payload = json.load(handle)
        all_chunks.extend(Chunk(**item) for item in payload.get("chunks", []))
    return all_chunks
