"""Response models for GET /api/v1/health."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class DatabaseStatus(BaseModel):
    status: Literal["connected", "error"]
    path: str
    error: str | None = None


class ToolStatus(BaseModel):
    available: bool
    required: bool
    version: str | None = None
    details: str | None = None


class LimitsStatus(BaseModel):
    max_image_bytes: int
    max_image_pixels: int
    max_pdf_bytes: int
    max_pdf_pages_processed: int
    max_pdf_thumbnail_pages: int
    max_pdf_render_dpi: int
    pdf_processing_timeout_seconds: int
    exiftool_timeout_seconds: int


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    app_name: str
    version: str
    environment: str
    database: DatabaseStatus
    limits: LimitsStatus
    tools: dict[str, ToolStatus]
