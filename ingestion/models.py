"""Data models for the ingestion pipeline."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Literal


SectionType = Literal[
    "scheme_details",
    "fund_management",
    "exit_load_tax",
    "benchmark_risk",
    "holdings",
    "amc_overview",
]


@dataclass
class CorpusEntry:
    id: int
    type: str
    name: str
    slug: str
    url: str
    category: str
    sub_category: str

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CorpusEntry:
        return cls(
            id=data["id"],
            type=data["type"],
            name=data["name"],
            slug=data["slug"],
            url=data["url"],
            category=data["category"],
            sub_category=data["sub_category"],
        )


@dataclass
class FetchResult:
    slug: str
    url: str
    success: bool
    raw_path: str | None = None
    parsed_data: dict[str, Any] | None = None
    error: str | None = None
    fetched_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


@dataclass
class Chunk:
    doc_id: str
    source_url: str
    scheme_name: str
    amc: str
    category: str
    sub_category: str
    section: SectionType
    content: str
    last_updated: str
    chunk_index: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class UrlIngestionResult:
    slug: str
    url: str
    success: bool
    chunk_count: int = 0
    sections: list[str] = field(default_factory=list)
    error: str | None = None


@dataclass
class IngestionLog:
    started_at: str
    completed_at: str | None
    total_urls: int
    successful_urls: int
    failed_urls: int
    total_chunks: int
    results: list[UrlIngestionResult] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "total_urls": self.total_urls,
            "successful_urls": self.successful_urls,
            "failed_urls": self.failed_urls,
            "total_chunks": self.total_chunks,
            "results": [asdict(result) for result in self.results],
        }


@dataclass
class IndexBuildResult:
    success: bool
    chunk_count: int = 0
    built_at: str | None = None
    error: str | None = None
    atomic_swap: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PipelineRunLog:
    """Full ingestion + index rebuild run (scheduler or manual pipeline)."""

    started_at: str
    completed_at: str | None
    trigger: str
    ingestion: IngestionLog
    index_build: IndexBuildResult | None = None

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "trigger": self.trigger,
            **self.ingestion.to_dict(),
        }
        if self.index_build is not None:
            payload["index_build"] = self.index_build.to_dict()
        return payload
