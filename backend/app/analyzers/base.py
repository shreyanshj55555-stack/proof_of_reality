"""Shared base types for pluggable forensic analyzers (Reality Check)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, Protocol

from app.schemas.common import EvidenceType

FindingStatus = Literal["pass", "warning", "inconclusive", "error"]
FindingCategory = Literal["integrity", "metadata", "structure", "visual_anomaly", "security_risk"]
Severity = Literal["info", "low", "medium", "high"]
Confidence = Literal["low", "medium", "high"]


@dataclass(frozen=True)
class MetadataDraft:
    source_tool: str
    group_name: str
    key_name: str
    value_text: str


@dataclass(frozen=True)
class ArtifactDraft:
    artifact_type: str  # e.g., ela_heatmap
    vault_filename: str  # UUID filename inside storage/artifacts/
    mime_type: str
    caption: str
    page_number: int | None = None


@dataclass(frozen=True)
class FindingDraft:
    rule_id: str
    test_name: str
    status: FindingStatus
    category: FindingCategory
    severity: Severity
    confidence: Confidence
    title_public: str
    title_technical: str
    observation_public: str
    observation_technical: str
    explanation: str
    benign_explanation: str
    limitations: str
    artifact_ref_index: int | None = None  # index into AnalysisOutput.artifacts
    technical_details: dict[str, Any] = field(default_factory=dict)


@dataclass
class AnalysisOutput:
    analyzer_name: str
    analyzer_version: str
    tool_versions: dict[str, str | None]
    findings: list[FindingDraft] = field(default_factory=list)
    metadata_entries: list[MetadataDraft] = field(default_factory=list)
    artifacts: list[ArtifactDraft] = field(default_factory=list)
    status: Literal["completed", "partial", "failed"] = "completed"
    error_message: str | None = None


class BaseAnalyzer(Protocol):
    name: str
    version: str
    supported_evidence_type: EvidenceType

    def analyze(self, file_path: Path, artifacts_dir: Path, max_image_pixels: int) -> AnalysisOutput:
        ...
