"""FastAPI application — chat API and static UI (Phase 5)."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import TYPE_CHECKING

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from app.config import PROJECT_ROOT, Settings, get_settings
from app.rag import ChatResponse, get_rag_pipeline
from app.schemas import ChatRequest, ChatResponseSchema, HealthResponse

if TYPE_CHECKING:
    from apscheduler.schedulers.background import BackgroundScheduler

UI_DIR = PROJECT_ROOT / "ui"
logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build and configure the FastAPI application."""
    app_settings = settings or get_settings()
    scheduler: BackgroundScheduler | None = None

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        nonlocal scheduler
        if app_settings.scheduler_enabled:
            from ingestion.scheduler import start_scheduler, stop_scheduler

            scheduler = start_scheduler(app_settings)
            if scheduler is not None:
                logger.info(
                    "Daily scheduler enabled (%02d:%02d %s)",
                    app_settings.scheduler_hour,
                    app_settings.scheduler_minute,
                    app_settings.scheduler_timezone,
                )
            else:
                logger.info(
                    "Daily scheduler not started in this worker (another process owns the lock)"
                )
        yield
        if scheduler is not None:
            from ingestion.scheduler import stop_scheduler

            stop_scheduler(scheduler)

    app = FastAPI(
        title="HDFC Mutual Fund FAQ Assistant",
        description="Facts-only RAG assistant for HDFC mutual fund schemes.",
        version="0.1.0",
        lifespan=lifespan,
    )

    limiter = Limiter(key_func=get_remote_address)
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    chat_rate_limit = (
        f"{app_settings.rate_limit_per_minute}/minute"
        if app_settings.rate_limit_enabled
        else "10000/minute"
    )

    @app.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        from ingestion.scheduler import scheduler_status

        pipeline = get_rag_pipeline()
        return HealthResponse(
            index_ready=pipeline.retriever.index_ready,
            scheduler=scheduler_status(app_settings),
        )

    @app.post("/api/chat", response_model=ChatResponseSchema)
    @limiter.limit(chat_rate_limit)
    def chat(request: Request, payload: ChatRequest) -> ChatResponseSchema:
        question = payload.question.strip()
        if not question:
            raise HTTPException(status_code=422, detail="Question cannot be empty.")

        max_length = app_settings.max_question_length
        if len(question) > max_length:
            raise HTTPException(
                status_code=422,
                detail=f"Question exceeds maximum length of {max_length} characters.",
            )

        pipeline = get_rag_pipeline()
        response = pipeline.answer(question)
        return _to_schema(response)

    @app.get("/")
    def index() -> FileResponse:
        chat_page = UI_DIR / "chat.html"
        if not chat_page.is_file():
            raise HTTPException(status_code=404, detail="Chat UI not found.")
        return FileResponse(chat_page)

    if UI_DIR.is_dir():
        app.mount("/ui", StaticFiles(directory=str(UI_DIR)), name="ui")

    return app


def _to_schema(response: ChatResponse) -> ChatResponseSchema:
    return ChatResponseSchema(
        answer=response.answer,
        source_url=response.source_url,
        last_updated=response.last_updated,
        type=response.type,
    )


app = create_app()


def run_server(settings: Settings | None = None) -> None:
    """Start the API server with uvicorn."""
    import uvicorn

    app_settings = settings or get_settings()
    uvicorn.run(
        "app.main:app",
        host=app_settings.api_host,
        port=app_settings.api_port,
        reload=False,
    )


if __name__ == "__main__":
    run_server()
