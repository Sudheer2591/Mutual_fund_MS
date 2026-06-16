"""Centralized application configuration loaded from environment variables."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_DIR = DATA_DIR / "raw"
PROCESSED_DATA_DIR = DATA_DIR / "processed"
INDEX_DATA_DIR = DATA_DIR / "index"
INDEX_STAGING_DIR = DATA_DIR / "index_staging"
INDEX_PREVIOUS_DIR = DATA_DIR / "index_previous"
CORPUS_URLS_PATH = DATA_DIR / "corpus_urls.json"
PROMPTS_DIR = PROJECT_ROOT / "prompts"
INGESTION_LOG_PATH = DATA_DIR / "ingestion_log.json"


class Settings(BaseSettings):
    """Application settings with defaults; secrets come from environment only."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Paths (not overridable via env for consistency)
    project_root: Path = Field(default=PROJECT_ROOT)
    data_dir: Path = Field(default=DATA_DIR)
    raw_data_dir: Path = Field(default=RAW_DATA_DIR)
    processed_data_dir: Path = Field(default=PROCESSED_DATA_DIR)
    index_data_dir: Path = Field(default=INDEX_DATA_DIR)
    index_staging_dir: Path = Field(default=INDEX_STAGING_DIR)
    index_previous_dir: Path = Field(default=INDEX_PREVIOUS_DIR)
    corpus_urls_path: Path = Field(default=CORPUS_URLS_PATH)
    prompts_dir: Path = Field(default=PROMPTS_DIR)
    ingestion_log_path: Path = Field(default=INGESTION_LOG_PATH)

    # LLM (Groq — OpenAI-compatible API)
    llm_provider: Literal["groq", "ollama"] = "groq"
    groq_api_key: str | None = None
    groq_model: str = "llama-3.3-70b-versatile"
    groq_base_url: str = "https://api.groq.com"

    # Local LLM fallback
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2"

    # Embeddings (local by default — no API key required)
    embedding_provider: Literal["sentence-transformers"] = "sentence-transformers"
    sentence_transformer_model: str = "all-MiniLM-L6-v2"

    # RAG
    top_k: int = Field(default=5, ge=1, le=20)
    max_sentences: int = Field(default=3, ge=1, le=10)
    retrieval_score_threshold: float = Field(default=0.35, ge=0.0, le=1.0)
    chroma_collection_name: str = "mf_corpus_chunks"
    section_boost: float = Field(default=0.12, ge=0.0, le=1.0)

    # API
    api_host: str = "0.0.0.0"
    api_port: int = Field(default=8000, ge=1, le=65535)
    max_question_length: int = Field(default=1000, ge=1, le=10000)
    rate_limit_enabled: bool = True
    rate_limit_per_minute: int = Field(default=30, ge=1, le=1000)

    # Scheduler
    scheduler_enabled: bool = True
    scheduler_hour: int = Field(default=10, ge=0, le=23)
    scheduler_minute: int = Field(default=0, ge=0, le=59)
    scheduler_timezone: str = "Asia/Kolkata"

    # Fetch / ingestion
    fetch_timeout_seconds: int = Field(default=30, ge=5, le=300)
    fetch_retry_count: int = Field(default=3, ge=0, le=10)
    fetch_delay_seconds: float = Field(default=2.0, ge=0.0, le=60.0)

    @field_validator("groq_api_key", mode="before")
    @classmethod
    def empty_key_to_none(cls, value: Any) -> str | None:
        if value is None or str(value).strip() == "":
            return None
        return str(value).strip()

    def require_groq_api_key(self) -> str:
        """Return Groq API key or raise if missing (Phase 4+)."""
        if not self.groq_api_key:
            raise ValueError(
                "GROQ_API_KEY is not set. Add it to your .env file before using the LLM."
            )
        return self.groq_api_key

    def ensure_data_directories(self) -> None:
        """Create data directories if they do not exist."""
        for directory in (
            self.data_dir,
            self.raw_data_dir,
            self.processed_data_dir,
            self.index_data_dir,
            self.index_staging_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)

    def load_corpus_manifest(self) -> dict[str, Any]:
        """Load and return the canonical corpus URL manifest."""
        if not self.corpus_urls_path.is_file():
            raise FileNotFoundError(
                f"Corpus manifest not found: {self.corpus_urls_path}"
            )
        with self.corpus_urls_path.open(encoding="utf-8") as handle:
            return json.load(handle)

    def validate_corpus_manifest(self) -> None:
        """Ensure corpus manifest has 17 unique URLs."""
        manifest = self.load_corpus_manifest()
        entries = manifest.get("entries", [])
        urls = [entry["url"].strip().rstrip("/").lower() for entry in entries]
        if len(entries) != 17:
            raise ValueError(f"Expected 17 corpus entries, found {len(entries)}")
        if len(set(urls)) != len(urls):
            raise ValueError("Duplicate URLs found in corpus manifest")


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    settings = Settings()
    settings.ensure_data_directories()
    return settings
