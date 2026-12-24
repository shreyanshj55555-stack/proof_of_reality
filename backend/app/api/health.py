"""Health check endpoint reporting real DB, limits, and tool availability."""

from __future__ import annotations

from fastapi import APIRouter

from app.config import settings
from app.db.database import check_database_connection
from app.schemas.health import DatabaseStatus, HealthResponse, LimitsStatus
from app.services.tool_check import check_all_tools

router = APIRouter(tags=["system"])


@router.get("/health", response_model=HealthResponse)
def get_health() -> HealthResponse:
    db_ok, db_error = check_database_connection(settings.db_path)
    tools = check_all_tools(configured_exiftool_path=settings.exiftool_path)

    required_tools_ok = all(
        status.available for status in tools.values() if status.required
    )
    overall_status = "ok" if (db_ok and required_tools_ok) else "degraded"

    return HealthResponse(
        status=overall_status,
        app_name=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
        database=DatabaseStatus(
            status="connected" if db_ok else "error",
            path=settings.relative_db_path,
            error=db_error,
        ),
        limits=LimitsStatus(
            max_image_bytes=settings.limits.max_image_bytes,
            max_image_pixels=settings.limits.max_image_pixels,
            max_pdf_bytes=settings.limits.max_pdf_bytes,
            max_pdf_pages_processed=settings.limits.max_pdf_pages_processed,
            max_pdf_thumbnail_pages=settings.limits.max_pdf_thumbnail_pages,
            max_pdf_render_dpi=settings.limits.max_pdf_render_dpi,
            pdf_processing_timeout_seconds=settings.limits.pdf_processing_timeout_seconds,
            exiftool_timeout_seconds=settings.limits.exiftool_timeout_seconds,
        ),
        tools=tools,
    )
