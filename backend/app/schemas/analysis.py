"""Pydantic schemas for Reality Check — Image Forensics (Milestone 3)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.common import AuthenticityLabel, EvidenceType, IntegrityStatus, Mode

FindingStatus = Literal["pass", "warning", "inconclusive", "error"]
FindingCategory = Literal["integrity", "metadata", "structure", "visual_anomaly", "security_risk"]
Severity = Literal["info", "low", "medium", "high"]
Confidence = Literal["low", "medium", "high"]
AnalysisRunStatus = Literal["running", "completed", "partial", "failed"]


class AnalyzeRequest(BaseModel):
    force_rerun: bool = False


class AnalysisFinding(BaseModel):
    id: str
    finding_code: str
    rule_id: str
    test_name: str
    status: FindingStatus
    category: FindingCategory
    severity: Severity
    confidence: Confidence
    title: str
    observation: str
    explanation: str
    benign_explanation: str
    limitations: str
    artifact_id: str | None = None
    artifact_url: str | None = None
    technical_details: dict[str, Any] | None = None


class DerivedArtifactItem(BaseModel):
    id: str
    artifact_type: str
    page_number: int | None = None
    mime_type: str
    caption: str
    url: str
    is_derived: Literal[True] = True
    created_at: str


class MetadataEntryItem(BaseModel):
    source_tool: str
    group_name: str
    key_name: str
    value_text: str


class AnalysisRunInfo(BaseModel):
    id: str
    evidence_id: str
    analyzer_name: str
    analyzer_version: str
    status: AnalysisRunStatus
    tool_versions: dict[str, str | None]
    error_message: str | None = None
    started_at: str
    completed_at: str | None = None


class ImageAnalysisResponse(BaseModel):
    evidence_id: str
    evidence_type: EvidenceType = "image"
    mode: Mode
    run: AnalysisRunInfo
    integrity_status: IntegrityStatus
    authenticity_label: AuthenticityLabel
    summary_public: str
    summary_technical: str
    limitations_note: str
    image_properties: dict[str, str] = Field(default_factory=dict)
    exif_metadata: dict[str, str] = Field(default_factory=dict)
    phash: str | None = None
    phash_note: str | None = None
    pdf_metadata: dict[str, str] = Field(default_factory=dict)
    pdf_structure: dict[str, str] = Field(default_factory=dict)
    artifacts: list[DerivedArtifactItem] = Field(default_factory=list)
    findings: list[AnalysisFinding] = Field(default_factory=list)
    metadata_entries: list[MetadataEntryItem] = Field(default_factory=list)


EvidenceAnalysisResponse = ImageAnalysisResponse
