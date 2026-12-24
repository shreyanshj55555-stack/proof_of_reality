"""FastAPI entry point for PROOF OF REALITY (Milestone 1: Skeleton & Health Check)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.health import router as health_router
from app.config import settings
from app.db.init_db import init_database


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Prepare local storage directories and SQLite tables on startup."""
    settings.ensure_storage_dirs()
    init_database(settings.db_path)
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "Local-first hybrid AI-powered digital forensic investigation platform. "
        "Milestone 1 provides the project skeleton and health check endpoint only."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Accept"],
)

app.include_router(health_router, prefix="/api/v1")


@app.get("/", tags=["system"])
def root() -> dict[str, str]:
    """Simple root message pointing developers to interactive docs and health check."""
    return {
        "app": settings.app_name,
        "version": settings.app_version,
        "health": "/api/v1/health",
        "docs": "/docs",
    }
