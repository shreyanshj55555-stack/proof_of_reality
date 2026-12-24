"""Pydantic schemas for Evidence DNA endpoints (Milestone 2)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.common import AuthenticityLabel, EvidenceType, IntegrityStatus, Mode


class IntegrityPillar(BaseModel):
    status: IntegrityStatus
    explanation: str
    last_verified_at: str | None = None
    scope_note: str


class AuthenticityPillar(BaseModel):
    label: AuthenticityLabel
    explanation: str


class TruthfulnessPillar(BaseModel):
    status: Literal["not_determinable_by_file_analysis"] = "not_determinable_by_file_analysis"
    explanation: str


class PillarsBlock(BaseModel):
    integrity: IntegrityPillar
    authenticity_signals: AuthenticityPillar
    truthfulness: TruthfulnessPillar


class EvidenceSummary(BaseModel):
    """Public-safe evidence representation (never exposes local filesystem paths)."""

    id: str
    case_id: str | None = None
    mode: Mode
    original_filename: str
    declared_extension: str
    detected_mime: str
    evidence_type: EvidenceType
    file_size_bytes: int
    sha256: str
    integrity_status: IntegrityStatus
    authenticity_label: AuthenticityLabel
    notes: str
    last_verified_at: str | None = None
    ingested_at: str


class EvidenceIngestResponse(EvidenceSummary):
    upload_status: Literal["registered"] = "registered"
    matching_evidence_ids: list[str] = Field(default_factory=list)
    fingerprint_explanation: str
    truthfulness_note: str
    integrity_scope_note: str


class EvidenceDetailResponse(EvidenceSummary):
    pillars: PillarsBlock
    fingerprint_explanation: str
    matching_evidence_ids: list[str] = Field(default_factory=list)


class EvidenceListResponse(BaseModel):
    items: list[EvidenceSummary]
    total: int
    limit: int
    offset: int


class IntegrityVerificationResponse(BaseModel):
    evidence_id: str
    recorded_sha256: str
    current_sha256: str | None
    matches: bool
    integrity_status: IntegrityStatus
    dna_chain_valid: bool
    verified_at: str
    message: str
    scope_note: str


class CustodyEvent(BaseModel):
    id: int
    evidence_id: str
    event_type: str
    actor: str
    summary: str
    details: dict[str, Any]
    prev_event_hash: str | None
    event_hash: str
    created_at: str


class CustodyHistoryResponse(BaseModel):
    evidence_id: str
    chain_valid: bool
    limitation_note: str
    items: list[CustodyEvent]


class CreateCustodyNoteRequest(BaseModel):
    summary: str = Field(..., min_length=1, max_length=500)
    details: dict[str, Any] = Field(default_factory=dict)
