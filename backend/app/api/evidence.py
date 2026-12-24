"""Evidence DNA endpoints (Milestone 2): upload, list, detail, verify, history, download."""

from __future__ import annotations

from fastapi import APIRouter, File, Form, Query, UploadFile
from fastapi.responses import FileResponse

from app.analyzers.file_type import (
    extract_declared_extension,
    sanitize_display_filename,
    validate_declared_extension,
)
from app.config import settings
from app.schemas.common import EvidenceType, Mode
from app.schemas.evidence import (
    CreateCustodyNoteRequest,
    CustodyEvent,
    CustodyHistoryResponse,
    EvidenceDetailResponse,
    EvidenceIngestResponse,
    EvidenceListResponse,
    IntegrityVerificationResponse,
)
from app.services.dna_service import (
    add_custody_note,
    get_download_target,
    get_evidence_detail,
    get_evidence_history,
    list_evidence,
    register_evidence,
    verify_evidence_integrity,
)
from app.services.storage_service import remove_vault_file_safely, stream_validate_and_store

router = APIRouter(prefix="/evidence", tags=["evidence-dna"])


@router.post("", response_model=EvidenceIngestResponse, status_code=201)
async def upload_evidence(
    file: UploadFile = File(...),
    mode: Mode = Form("public"),
    notes: str = Form(""),
) -> EvidenceIngestResponse:
    """Safely ingest an image or PDF, compute SHA-256 while streaming, and log INGESTED event."""
    sanitized_name = sanitize_display_filename(file.filename)
    declared_ext = extract_declared_extension(sanitized_name)
    declared_family = validate_declared_extension(declared_ext)

    stored = await stream_validate_and_store(
        upload=file,
        declared_family=declared_family,
        settings=settings,
    )
    try:
        return register_evidence(
            settings,
            stored=stored,
            original_filename=sanitized_name,
            declared_extension=declared_ext,
            mode=mode,
            notes=notes,
        )
    except Exception:
        remove_vault_file_safely(settings, stored.vault_filename)
        raise


@router.get("", response_model=EvidenceListResponse)
def get_evidence_list(
    mode: Mode | None = Query(None),
    evidence_type: EvidenceType | None = Query(None),
    sha256: str | None = Query(None),
    q: str | None = Query(None),
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> EvidenceListResponse:
    return list_evidence(
        settings,
        mode=mode,
        evidence_type=evidence_type,
        sha256=sha256,
        q=q,
        limit=limit,
        offset=offset,
    )


@router.get("/{evidence_id}", response_model=EvidenceDetailResponse)
def get_evidence(evidence_id: str) -> EvidenceDetailResponse:
    return get_evidence_detail(settings, evidence_id)


@router.post("/{evidence_id}/verify-integrity", response_model=IntegrityVerificationResponse)
def verify_integrity(evidence_id: str) -> IntegrityVerificationResponse:
    return verify_evidence_integrity(settings, evidence_id)


@router.get("/{evidence_id}/dna/events", response_model=CustodyHistoryResponse)
def get_custody_history(evidence_id: str) -> CustodyHistoryResponse:
    return get_evidence_history(settings, evidence_id)


@router.post("/{evidence_id}/dna/events", response_model=CustodyEvent, status_code=201)
def create_custody_note(
    evidence_id: str,
    payload: CreateCustodyNoteRequest,
) -> CustodyEvent:
    return add_custody_note(
        settings,
        evidence_id=evidence_id,
        summary=payload.summary,
        details=payload.details,
    )


@router.get("/{evidence_id}/download")
def download_evidence(evidence_id: str) -> FileResponse:
    file_path, display_name, detected_mime = get_download_target(settings, evidence_id)
    # Use a safe ASCII-friendly download header while keeping X-Content-Type-Options: nosniff
    return FileResponse(
        path=file_path,
        media_type=detected_mime,
        filename=display_name,
        headers={"X-Content-Type-Options": "nosniff"},
    )
