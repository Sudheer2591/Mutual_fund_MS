"""Tests for FastAPI chat API and health endpoint (Phase 5)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.rag import ChatResponse

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def test_create_app_registers_rate_limiter() -> None:
    settings = Settings(
        _env_file=None,
        project_root=PROJECT_ROOT,
        scheduler_enabled=False,
        rate_limit_enabled=True,
        rate_limit_per_minute=10,
    )
    app = create_app(settings)
    assert app.state.limiter is not None


@pytest.fixture
def api_settings() -> Settings:
    return Settings(
        _env_file=None,
        project_root=PROJECT_ROOT,
        max_question_length=100,
        scheduler_enabled=False,
        rate_limit_enabled=False,
    )


@pytest.fixture
def client(api_settings: Settings) -> TestClient:
    app = create_app(api_settings)
    return TestClient(app)


def test_health_returns_ok(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert "index_ready" in payload


def test_root_serves_chat_ui(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert "text/html" in response.headers.get("content-type", "")
    assert "HDFC Mutual Fund FAQ Assistant" in response.text
    assert "Facts-only. No investment advice." in response.text


def test_chat_empty_question_returns_422(client: TestClient) -> None:
    response = client.post("/api/chat", json={"question": "   "})
    assert response.status_code == 422
    assert "empty" in response.json()["detail"].lower()


def test_chat_question_too_long_returns_422(client: TestClient) -> None:
    response = client.post("/api/chat", json={"question": "x" * 101})
    assert response.status_code == 422
    assert "maximum length" in response.json()["detail"].lower()


def test_chat_wrong_method_returns_405(client: TestClient) -> None:
    response = client.get("/api/chat")
    assert response.status_code == 405


@patch("app.main.get_rag_pipeline")
def test_chat_advisory_returns_refusal(mock_pipeline, client: TestClient) -> None:
    mock_pipeline.return_value.answer.return_value = ChatResponse(
        answer="I provide facts only, not investment advice.\n\nLast updated from sources: 2026-06-01",
        source_url="https://www.amfiindia.com/",
        last_updated="2026-06-01",
        type="refusal",
    )

    response = client.post(
        "/api/chat",
        json={"question": "Should I invest in HDFC Small Cap?"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["type"] == "refusal"
    assert payload["source_url"].startswith("https://")
    assert "answer" in payload
    assert "last_updated" in payload


@patch("app.main.get_rag_pipeline")
def test_chat_pii_returns_block_response(mock_pipeline, client: TestClient) -> None:
    mock_pipeline.return_value.answer.return_value = ChatResponse(
        answer="Please do not share personal information.\n\nLast updated from sources: 2026-06-01",
        source_url="https://www.sebi.gov.in/",
        last_updated="2026-06-01",
        type="pii_block",
    )

    response = client.post(
        "/api/chat",
        json={"question": "My PAN is ABCDE1234F"},
    )
    assert response.status_code == 200
    assert response.json()["type"] == "pii_block"


@patch("app.main.get_rag_pipeline")
def test_chat_factual_response_schema(mock_pipeline, client: TestClient) -> None:
    mock_pipeline.return_value.answer.return_value = ChatResponse(
        answer="The expense ratio is 0.11%.\n\nLast updated from sources: 2026-06-10",
        source_url="https://groww.in/mutual-funds/hdfc-overnight-fund-direct-growth",
        last_updated="2026-06-10",
        type="answer",
    )

    response = client.post(
        "/api/chat",
        json={"question": "What is the expense ratio of HDFC Overnight Fund Direct Growth?"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert set(payload.keys()) == {"answer", "source_url", "last_updated", "type"}
    assert payload["type"] == "answer"
    assert payload["last_updated"] == "2026-06-10"
