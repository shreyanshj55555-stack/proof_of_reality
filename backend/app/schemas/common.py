"""Shared error envelope, enums, and application exception types."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel

Mode = Literal["public", "professional"]
EvidenceType = Literal["image", "pdf", "video", "audio"]
IntegrityStatus = Literal["matched_at_ingest", "verified_match", "mismatch_detected"]
AuthenticityLabel = Literal[
    "not_analyzed",
    "no_technical_anomalies_observed",
    "informational_notes_only",
    "review_recommended",
    "inconclusive",
]


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: dict[str, Any] = {}


class ErrorResponse(BaseModel):
    error: ErrorDetail


class AppError(Exception):
    """Structured HTTP error serialized with the standard API error envelope."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details or {}
