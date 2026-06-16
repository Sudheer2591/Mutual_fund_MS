"""Fetch and parse Groww mutual fund pages."""

from __future__ import annotations

import json
import re
import time
from datetime import datetime, timezone
from html import unescape
from pathlib import Path
from typing import Any

import httpx
from bs4 import BeautifulSoup

from app.config import Settings
from ingestion.models import CorpusEntry, FetchResult

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


def extract_next_data(html: str) -> dict[str, Any]:
    """Extract Groww page JSON embedded in __NEXT_DATA__."""
    soup = BeautifulSoup(html, "lxml")
    script = soup.find("script", id="__NEXT_DATA__")
    if not script or not script.string:
        raise ValueError("__NEXT_DATA__ script tag not found")
    return json.loads(script.string)


def parse_page_props(next_data: dict[str, Any]) -> dict[str, Any]:
    """Return normalized parsed payload from Groww page props."""
    page_props = next_data.get("props", {}).get("pageProps", {})
    if "mfServerSideData" in page_props:
        return parse_scheme_payload(page_props["mfServerSideData"])
    if "amcMainPageData" in page_props:
        return parse_amc_payload(page_props["amcMainPageData"])
    raise ValueError("Unsupported Groww page structure")


def parse_scheme_payload(mf: dict[str, Any]) -> dict[str, Any]:
    """Normalize scheme page mfServerSideData."""
    category_info = mf.get("category_info") or {}
    amc_info = mf.get("amc_info") or {}
    return {
        "page_type": "scheme",
        "scheme_name": mf.get("scheme_name") or mf.get("fund_name"),
        "fund_house": mf.get("fund_house") or amc_info.get("name"),
        "category": mf.get("category"),
        "sub_category": mf.get("sub_category"),
        "nav": mf.get("nav"),
        "nav_date": mf.get("nav_date"),
        "aum": mf.get("aum"),
        "expense_ratio": mf.get("expense_ratio"),
        "min_investment_amount": mf.get("min_investment_amount"),
        "mini_additional_investment": mf.get("mini_additional_investment"),
        "min_sip_investment": mf.get("min_sip_investment"),
        "exit_load": mf.get("exit_load"),
        "stamp_duty": mf.get("stamp_duty"),
        "tax_implication": category_info.get("tax_impact"),
        "benchmark": mf.get("benchmark") or mf.get("benchmark_name"),
        "risk": mf.get("nfo_risk"),
        "groww_rating": mf.get("groww_rating"),
        "investment_objective": mf.get("description"),
        "lock_in": mf.get("lock_in"),
        "launch_date": mf.get("launch_date"),
        "fund_manager_details": mf.get("fund_manager_details") or [],
        "holdings": mf.get("holdings") or [],
        "amc_info": amc_info,
        "scheme_info_link": mf.get("scheme_info_link"),
        "sid_url": mf.get("sid_url"),
    }


def parse_amc_payload(amc_blocks: list[dict[str, Any]]) -> dict[str, Any]:
    """Normalize AMC overview page data."""
    key_info: dict[str, Any] = {}
    overview_html = ""
    scheme_count = 0

    for block in amc_blocks:
        if block.get("search_id") == "hdfc-mutual-funds" and block.get("key_information"):
            key_info = block["key_information"]
        if block.get("total_results") is not None:
            scheme_count = block.get("total_results") or 0
        for amc in block.get("amcs", []):
            if amc.get("search_id") == "hdfc-mutual-funds":
                key_info.setdefault("rank", amc.get("rank"))
                key_info.setdefault("fund_house", amc.get("name"))

    for block in amc_blocks:
        content_list = block.get("contentList") or block.get("content_list") or []
        for item in content_list:
            title = (item.get("title") or "").strip()
            if title == "HDFC Mutual Fund":
                overview_html = item.get("content") or ""

    return {
        "page_type": "amc",
        "fund_house": key_info.get("fund_house") or "HDFC Mutual Fund",
        "total_aum": key_info.get("total_aum"),
        "incorporation_date": key_info.get("amc_incorporation_date"),
        "rank": key_info.get("rank"),
        "address": key_info.get("address"),
        "ceo": key_info.get("ceo"),
        "cio": key_info.get("cio"),
        "scheme_count": scheme_count,
        "overview_text": html_to_text(overview_html),
        "sponsor_name": key_info.get("sponsor_name"),
        "trustee_organisation": key_info.get("trustee_organisation"),
    }


def html_to_text(html: str) -> str:
    """Convert simple HTML content to plain text."""
    if not html:
        return ""
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html, flags=re.I | re.S)
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
    text = re.sub(r"</p\s*>", "\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = unescape(text)
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line).strip()


def fetch_page(url: str, settings: Settings) -> str:
    """Fetch HTML for a Groww URL with retries."""
    last_error: Exception | None = None
    headers = {"User-Agent": USER_AGENT, "Accept-Language": "en-IN,en;q=0.9"}

    for attempt in range(settings.fetch_retry_count + 1):
        try:
            with httpx.Client(
                headers=headers,
                timeout=settings.fetch_timeout_seconds,
                follow_redirects=True,
            ) as client:
                response = client.get(url)
                response.raise_for_status()
                return response.text
        except Exception as exc:  # noqa: BLE001 - retry all fetch failures
            last_error = exc
            if attempt < settings.fetch_retry_count:
                time.sleep(settings.fetch_delay_seconds * (attempt + 1))

    raise RuntimeError(f"Failed to fetch {url}: {last_error}") from last_error


def save_raw_payload(raw_dir: Path, slug: str, payload: dict[str, Any]) -> Path:
    """Persist parsed JSON payload to data/raw/."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    path = raw_dir / f"{slug}.json"
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)
    return path


def fetch_and_parse(entry: CorpusEntry, settings: Settings) -> FetchResult:
    """Fetch a corpus URL and return parsed structured data."""
    try:
        html = fetch_page(entry.url, settings)
        next_data = extract_next_data(html)
        parsed = parse_page_props(next_data)
        raw_path = save_raw_payload(settings.raw_data_dir, entry.slug, parsed)
        return FetchResult(
            slug=entry.slug,
            url=entry.url,
            success=True,
            raw_path=str(raw_path),
            parsed_data=parsed,
        )
    except Exception as exc:  # noqa: BLE001 - per-URL failure logging
        return FetchResult(
            slug=entry.slug,
            url=entry.url,
            success=False,
            error=str(exc),
        )


def load_raw_payload(raw_dir: Path, slug: str) -> dict[str, Any] | None:
    """Load previously saved raw JSON for a slug."""
    path = raw_dir / f"{slug}.json"
    if not path.is_file():
        return None
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)
