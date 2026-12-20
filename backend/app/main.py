"""FastAPI application entry point for MockSarthi."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.api.routes import adaptive, analytics, auth, benchmark, evaluation, followup, health, hiring_drive, interview, job_description, personalization, question, recording, resume, video, voice
from backend.app.core.config import get_settings
from backend.app.core.exceptions import DatabaseConnectionError, register_exception_handlers
from backend.app.core.logging import configure_logging, get_logger
from backend.app.database.init_db import init_db

settings = get_settings()
configure_logging(settings.log_level)
logger = get_logger("main")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Handle application startup and shutdown tasks."""
    logger.info("Starting %s backend (%s)...", settings.app_name, settings.app_env)
    try:
        init_db()
    except DatabaseConnectionError as exc:
        logger.warning(
            "Startup database initialization skipped: %s. "
            "Health endpoint will report database as disconnected until PostgreSQL is available.",
            exc.message,
        )
    yield
    logger.info("Shutting down %s backend.", settings.app_name)


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    is_prod = settings.app_env.strip().lower() in {"prod", "production"}
    app = FastAPI(
        title=f"{settings.app_name} API",
        description="Backend API for MockSarthi — Your AI Interview Companion",
        version="1.0.0",
        debug=settings.debug,
        docs_url=None if is_prod else "/docs",
        redoc_url=None if is_prod else "/redoc",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(resume.router)
    app.include_router(job_description.router)
    app.include_router(question.router)
    app.include_router(interview.router)
    app.include_router(evaluation.router)
    app.include_router(adaptive.router)
    app.include_router(followup.router)
    app.include_router(voice.router)
    app.include_router(video.router)
    app.include_router(recording.router)
    app.include_router(analytics.router)
    app.include_router(benchmark.router)
    app.include_router(personalization.router)
    app.include_router(hiring_drive.router)

    @app.get("/", tags=["Root"])
    def root() -> dict[str, str]:
        return {
            "app": settings.app_name,
            "status": "running",
            "health": "/health",
        }

    return app


app = create_app()
