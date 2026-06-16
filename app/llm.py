"""LLM client for grounded answer generation (Groq / Ollama)."""

from __future__ import annotations

from functools import lru_cache

from groq import Groq
from openai import OpenAI

from app.config import Settings, get_settings

DEFAULT_TEMPERATURE = 0.1
DEFAULT_MAX_TOKENS = 256


def _normalize_groq_base_url(base_url: str) -> str:
    """Groq SDK appends /openai/v1/* — base must be https://api.groq.com only."""
    normalized = base_url.rstrip("/")
    if normalized.endswith("/openai/v1"):
        normalized = normalized[: -len("/openai/v1")]
    return normalized or "https://api.groq.com"


@lru_cache(maxsize=1)
def _get_groq_client(api_key: str, base_url: str) -> Groq:
    return Groq(api_key=api_key, base_url=_normalize_groq_base_url(base_url))


def generate_completion(
    system_prompt: str,
    user_prompt: str,
    settings: Settings | None = None,
    *,
    temperature: float = DEFAULT_TEMPERATURE,
    max_tokens: int = DEFAULT_MAX_TOKENS,
) -> str:
    """Generate a completion from the configured LLM provider."""
    settings = settings or get_settings()

    if settings.llm_provider == "groq":
        client = _get_groq_client(
            settings.require_groq_api_key(),
            settings.groq_base_url,
        )
        response = client.chat.completions.create(
            model=settings.groq_model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=temperature,
            max_tokens=max_tokens,
        )
        return (response.choices[0].message.content or "").strip()

    client = OpenAI(
        base_url=f"{settings.ollama_base_url.rstrip('/')}/v1",
        api_key="ollama",
    )
    response = client.chat.completions.create(
        model=settings.ollama_model,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=temperature,
        max_tokens=max_tokens,
    )
    return (response.choices[0].message.content or "").strip()
