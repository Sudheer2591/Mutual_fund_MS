"""API request and response schemas for the chat endpoint."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

ResponseType = Literal["answer", "refusal", "pii_block", "not_found", "error"]


class ChatRequest(BaseModel):
    question: str = Field(..., description="User question about HDFC mutual fund schemes")


class ChatResponseSchema(BaseModel):
    answer: str
    source_url: str
    last_updated: str
    type: ResponseType


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    index_ready: bool
    scheduler: dict[str, Any] | None = None
