"""Reality Check API routes (Milestone 3: Image Forensics & Derived Artifacts)."""

from __future__ import annotations

from fastapi import APIRouter, Body, Query
from fastapi.responses import FileResponse

from app.config import settings
from app.schemas.analysis import AnalyzeRequest, EvidenceAnalysisResponse
from app.schemas.common import Mode
from app.services.analysis_service import (
    get_artifact_download_target,
    get_latest_evidence_analysis,
    run_evidence_analysis,
)

router = APIRouter(tags=["reality-check"])


@router.post("/evidence/{evidence_id}/analyze", response_model=EvidenceAnalysisResponse)
def analyze_evidence(
    evidence_id: str,
    mode: Mode = Query("public"),
    payload: AnalyzeRequest | None = Body(default=None),
) -> EvidenceAnalysisResponse:
    """Run forensic checks (image or PDF) on registered evidence."""
    force_rerun = payload.force_rerun if payload is not None else False
    return run_evidence_analysis(
        settings,
        evidence_id=evidence_id,
        mode=mode,
        force_rerun=force_rerun,
    )


@router.get("/evidence/{evidence_id}/analysis", response_model=EvidenceAnalysisResponse)
def get_evidence_analysis(
    evidence_id: str,
    mode: Mode = Query("public"),
) -> EvidenceAnalysisResponse:
    """Retrieve the latest analysis run, findings, metadata, and derived artifacts."""
    return get_latest_evidence_analysis(settings, evidence_id=evidence_id, mode=mode)


@router.get("/artifacts/{artifact_id}")
def get_derived_artifact(artifact_id: str) -> FileResponse:
    """Serve a derived artifact image safely (never original evidence)."""
    artifact_path, mime_type = get_artifact_download_target(settings, artifact_id)
    return FileResponse(
        path=artifact_path,
        media_type=mime_type,
        headers={
            "X-Content-Type-Options": "nosniff",
            "X-Artifact-Type": "derived-visualization",
        },
    )
