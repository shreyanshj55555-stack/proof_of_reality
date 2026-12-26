"""Reality Check orchestration service (Milestone 3: Image Forensics).

Key rules enforced here:
- Verify stored vault file SHA-256 BEFORE running analysis; block analysis if mismatch detected.
- Never modify original evidence files.
- Never expose local filesystem paths in API responses.
- Never invent findings, confidence percentages, or manipulation probabilities.
- Persist analysis_runs, findings, metadata_entries, derived_artifacts, and ANALYZED custody event.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any
from uuid import uuid4

from app.analyzers.base import AnalysisOutput
from app.analyzers.image_analyzer import ImageAnalyzer
from app.analyzers.pdf_analyzer import PdfAnalyzer
from app.config import Settings
from app.db.database import get_connection
from app.schemas.analysis import (
    AnalysisFinding,
    AnalysisRunInfo,
    DerivedArtifactItem,
    EvidenceAnalysisResponse,
    ImageAnalysisResponse,
    MetadataEntryItem,
)
from app.schemas.common import AppError, AuthenticityLabel, EvidenceType, IntegrityStatus, Mode
from app.services.dna_service import (
    _append_event,
    _fetch_evidence_row,
    utc_now_iso,
    verify_evidence_integrity,
)
from app.services.storage_service import (
    remove_artifact_file_safely,
    resolve_artifact_path,
    resolve_vault_path,
)

PHASH_DISTINCTION_NOTE = (
    "Perceptual hash (pHash) estimates visual similarity for comparing resized or re-saved "
    "images later. Unlike SHA-256, pHash does NOT verify exact file bytes and does NOT prove "
    "authenticity."
)

ANALYSIS_LIMITATIONS_NOTE_IMAGE = (
    "Local image checks inspect file properties, embedded EXIF metadata, perceptual hash, "
    "and (for JPEGs) an Error Level Analysis preview. Missing EXIF metadata, resizing, or "
    "bright ELA areas happen routinely in genuine photos. Automated checks cannot prove "
    "whether an image is real, fake, or truthful."
)

ANALYSIS_LIMITATIONS_NOTE_PDF = (
    "Local PDF checks inspect document metadata, page structure, fonts, incremental update "
    "markers, embedded attachments, active actions, and signature field presence. Editing "
    "software tags or multiple revisions happen legitimately in everyday workflows, and "
    "metadata does not provide a complete edit history. Automated checks cannot prove "
    "whether a document is authentic or truthful."
)


def _derive_authenticity_label(output: AnalysisOutput) -> AuthenticityLabel:
    if output.status == "failed":
        return "inconclusive"
    statuses = {f.status for f in output.findings}
    if "error" in statuses:
        return "inconclusive"
    if "warning" in statuses:
        return "review_recommended"
    if output.status == "partial" and "inconclusive" in statuses:
        return "inconclusive"
    return "informational_notes_only"


def _build_summaries(
    evidence_type: EvidenceType,
    label: AuthenticityLabel,
    output: AnalysisOutput,
) -> tuple[str, str]:
    subject = "Document" if evidence_type == "pdf" else "Image"
    if label == "inconclusive":
        return (
            f"{subject} analysis could not complete all checks safely. No authenticity conclusion is made.",
            f"Analyzer '{output.analyzer_name}' ended with status '{output.status}'.",
        )
    if label == "review_recommended":
        return (
            f"{subject} checks completed with one or more observations worth reviewing. This is not a fake/real verdict.",
            "One or more findings returned 'warning' status; review supporting details and benign explanations.",
        )
    return (
        f"{subject} checks completed with informational notes only. No automatic fake/real verdict is made.",
        f"{subject} inspection completed with informational findings only (no warning-level anomalies flagged).",
    )


def run_evidence_analysis(
    settings: Settings,
    evidence_id: str,
    *,
    mode: Mode = "public",
    force_rerun: bool = False,
) -> EvidenceAnalysisResponse:
    """Verify SHA-256 integrity, run ImageAnalyzer or PdfAnalyzer, persist results, and log ANALYZED."""
    # 1. Check evidence exists and is a supported type (image or pdf)
    conn = get_connection(settings.db_path)
    try:
        row = _fetch_evidence_row(conn, evidence_id)
        evidence_type: EvidenceType = row["evidence_type"]
        vault_filename = str(row["vault_path"])
        if evidence_type not in {"image", "pdf"}:
            raise AppError(
                status_code=415,
                code="UNSUPPORTED_EVIDENCE_TYPE",
                message=(
                    f"Forensic analysis supports 'image' and 'pdf' evidence only "
                    f"(this item is '{evidence_type}')."
                ),
                details={"evidence_type": evidence_type},
            )
    finally:
        conn.close()

    # 2. Verify SHA-256 integrity BEFORE analysis (logs INTEGRITY_VERIFIED or INTEGRITY_MISMATCH)
    integrity_check = verify_evidence_integrity(settings, evidence_id)
    if not integrity_check.matches:
        raise AppError(
            status_code=409,
            code="INTEGRITY_MISMATCH",
            message=(
                "Analysis blocked because the stored file failed SHA-256 integrity "
                "verification against the intake fingerprint."
            ),
            details={
                "recorded_sha256": integrity_check.recorded_sha256,
                "current_sha256": integrity_check.current_sha256,
            },
        )

    vault_file = resolve_vault_path(settings, vault_filename)

    # Reuse latest completed run unless force_rerun is True
    if not force_rerun:
        existing = _try_get_latest_response(settings, evidence_id, mode)
        if existing is not None and existing.run.status == "completed":
            return existing

    # 3. Run lightweight local analyzer (never modifies original file)
    started_at = utc_now_iso()
    if evidence_type == "image":
        output = ImageAnalyzer().analyze(
            file_path=vault_file,
            artifacts_dir=settings.artifacts_dir,
            max_image_pixels=settings.limits.max_image_pixels,
        )
    else:
        output = PdfAnalyzer().analyze(
            file_path=vault_file,
            artifacts_dir=settings.artifacts_dir,
            max_pages_processed=settings.limits.max_pdf_pages_processed,
            max_thumbnail_pages=settings.limits.max_pdf_thumbnail_pages,
            max_render_dpi=settings.limits.max_pdf_render_dpi,
            timeout_seconds=settings.limits.pdf_processing_timeout_seconds,
        )
    completed_at = utc_now_iso()

    run_id = str(uuid4())
    authenticity_label = _derive_authenticity_label(output)
    created_artifact_filenames = [art.vault_filename for art in output.artifacts]

    # 4. Persist run, artifacts, findings, metadata, and ANALYZED custody event atomically
    conn = get_connection(settings.db_path)
    try:
        conn.execute(
            """
            INSERT INTO analysis_runs (
                id, evidence_id, analyzer_name, analyzer_version,
                status, tool_versions_json, error_message, started_at, completed_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                run_id,
                evidence_id,
                output.analyzer_name,
                output.analyzer_version,
                output.status,
                json.dumps(output.tool_versions, sort_keys=True),
                output.error_message,
                started_at,
                completed_at,
            ),
        )

        # Map artifact draft index -> persisted UUID
        artifact_ids: list[str] = []
        for art in output.artifacts:
            artifact_id = str(uuid4())
            artifact_ids.append(artifact_id)
            conn.execute(
                """
                INSERT INTO derived_artifacts (
                    id, evidence_id, analysis_run_id, artifact_type,
                    page_number, file_path, mime_type, caption, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    artifact_id,
                    evidence_id,
                    run_id,
                    art.artifact_type,
                    art.page_number,
                    art.vault_filename,
                    art.mime_type,
                    art.caption,
                    completed_at,
                ),
            )

        for idx, finding in enumerate(output.findings, start=1):
            finding_id = str(uuid4())
            finding_code = f"F-{idx:03d}"
            ref_artifact_id = (
                artifact_ids[finding.artifact_ref_index]
                if finding.artifact_ref_index is not None
                and 0 <= finding.artifact_ref_index < len(artifact_ids)
                else None
            )
            stored_details = {
                "test_name": finding.test_name,
                "status": finding.status,
                "explanation": finding.explanation,
                "artifact_id": ref_artifact_id,
                "details": finding.technical_details,
            }
            conn.execute(
                """
                INSERT INTO findings (
                    id, evidence_id, analysis_run_id, finding_code, rule_id,
                    category, severity, confidence, title_public, title_technical,
                    summary_public, summary_technical, benign_explanation,
                    limitations, technical_details_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    finding_id,
                    evidence_id,
                    run_id,
                    finding_code,
                    finding.rule_id,
                    finding.category,
                    finding.severity,
                    finding.confidence,
                    finding.title_public,
                    finding.title_technical,
                    finding.observation_public,
                    finding.observation_technical,
                    finding.benign_explanation,
                    finding.limitations,
                    json.dumps(stored_details, sort_keys=True),
                    completed_at,
                ),
            )

        for meta in output.metadata_entries:
            conn.execute(
                """
                INSERT INTO metadata_entries (
                    evidence_id, analysis_run_id, source_tool,
                    group_name, key_name, value_text
                ) VALUES (?, ?, ?, ?, ?, ?);
                """,
                (
                    evidence_id,
                    run_id,
                    meta.source_tool,
                    meta.group_name,
                    meta.key_name,
                    meta.value_text,
                ),
            )

        conn.execute(
            "UPDATE evidence_items SET authenticity_label = ? WHERE id = ?;",
            (authenticity_label, evidence_id),
        )

        _append_event(
            conn,
            evidence_id=evidence_id,
            event_type="ANALYZED",
            actor="local_user",
            summary=(
                f"{'PDF' if evidence_type == 'pdf' else 'Image'} analysis "
                f"({output.analyzer_name} v{output.analyzer_version}) "
                f"completed with status '{output.status}'."
            ),
            details={
                "analysis_run_id": run_id,
                "evidence_type": evidence_type,
                "analyzer_name": output.analyzer_name,
                "analyzer_version": output.analyzer_version,
                "status": output.status,
                "finding_count": len(output.findings),
                "artifact_count": len(output.artifacts),
                "authenticity_label": authenticity_label,
            },
            created_at=completed_at,
        )
        conn.commit()
    except Exception:
        for fname in created_artifact_filenames:
            remove_artifact_file_safely(settings, fname)
        raise
    finally:
        conn.close()

    return get_latest_evidence_analysis(settings, evidence_id, mode=mode)


def _try_get_latest_response(
    settings: Settings,
    evidence_id: str,
    mode: Mode,
) -> EvidenceAnalysisResponse | None:
    try:
        return get_latest_evidence_analysis(settings, evidence_id, mode=mode)
    except AppError as exc:
        if exc.code == "ANALYSIS_NOT_FOUND":
            return None
        raise


def get_latest_evidence_analysis(
    settings: Settings,
    evidence_id: str,
    *,
    mode: Mode = "public",
) -> EvidenceAnalysisResponse:
    """Retrieve the latest image or PDF analysis run, findings, metadata, and artifacts."""
    conn = get_connection(settings.db_path)
    try:
        ev_row = _fetch_evidence_row(conn, evidence_id)
        evidence_type: EvidenceType = ev_row["evidence_type"]
        integrity_status: IntegrityStatus = ev_row["integrity_status"]
        authenticity_label: AuthenticityLabel = ev_row["authenticity_label"]

        run_row = conn.execute(
            """
            SELECT * FROM analysis_runs
            WHERE evidence_id = ?
            ORDER BY started_at DESC, rowid DESC
            LIMIT 1;
            """,
            (evidence_id,),
        ).fetchone()
        if run_row is None:
            raise AppError(
                status_code=404,
                code="ANALYSIS_NOT_FOUND",
                message="No analysis has been run for this evidence item yet.",
            )

        run_id = str(run_row["id"])
        finding_rows = conn.execute(
            "SELECT * FROM findings WHERE analysis_run_id = ? ORDER BY finding_code ASC;",
            (run_id,),
        ).fetchall()
        meta_rows = conn.execute(
            "SELECT * FROM metadata_entries WHERE analysis_run_id = ? ORDER BY id ASC;",
            (run_id,),
        ).fetchall()
        artifact_rows = conn.execute(
            "SELECT * FROM derived_artifacts WHERE analysis_run_id = ? ORDER BY created_at ASC;",
            (run_id,),
        ).fetchall()
    finally:
        conn.close()

    run_info = AnalysisRunInfo(
        id=run_id,
        evidence_id=evidence_id,
        analyzer_name=str(run_row["analyzer_name"]),
        analyzer_version=str(run_row["analyzer_version"]),
        status=run_row["status"],
        tool_versions=json.loads(str(run_row["tool_versions_json"] or "{}")),
        error_message=str(run_row["error_message"]) if run_row["error_message"] else None,
        started_at=str(run_row["started_at"]),
        completed_at=str(run_row["completed_at"]) if run_row["completed_at"] else None,
    )

    artifacts = [
        DerivedArtifactItem(
            id=str(a["id"]),
            artifact_type=str(a["artifact_type"]),
            page_number=int(a["page_number"]) if a["page_number"] is not None else None,
            mime_type=str(a["mime_type"]),
            caption=str(a["caption"]),
            url=f"/api/v1/artifacts/{a['id']}",
            created_at=str(a["created_at"]),
        )
        for a in artifact_rows
    ]
    artifact_url_by_id = {a.id: a.url for a in artifacts}

    findings: list[AnalysisFinding] = []
    for f in finding_rows:
        stored = json.loads(str(f["technical_details_json"] or "{}"))
        artifact_id = stored.get("artifact_id")
        findings.append(
            AnalysisFinding(
                id=str(f["id"]),
                finding_code=str(f["finding_code"]),
                rule_id=str(f["rule_id"]),
                test_name=str(stored.get("test_name") or f["title_technical"]),
                status=stored.get("status", "inconclusive"),
                category=f["category"],
                severity=f["severity"],
                confidence=f["confidence"],
                title=str(f["title_public"] if mode == "public" else f["title_technical"]),
                observation=str(f["summary_public"] if mode == "public" else f["summary_technical"]),
                explanation=str(stored.get("explanation") or ""),
                benign_explanation=str(f["benign_explanation"]),
                limitations=str(f["limitations"]),
                artifact_id=artifact_id,
                artifact_url=artifact_url_by_id.get(artifact_id) if artifact_id else None,
                technical_details=stored.get("details") if mode == "professional" else None,
            )
        )

    image_properties: dict[str, str] = {}
    exif_metadata: dict[str, str] = {}
    phash_value: str | None = None
    pdf_metadata: dict[str, str] = {}
    pdf_structure: dict[str, str] = {}
    metadata_items: list[MetadataEntryItem] = []

    for m in meta_rows:
        group = str(m["group_name"])
        key = str(m["key_name"])
        val = str(m["value_text"])
        metadata_items.append(
            MetadataEntryItem(
                source_tool=str(m["source_tool"]),
                group_name=group,
                key_name=key,
                value_text=val,
            )
        )
        if group == "image_properties":
            image_properties[key] = val
        elif group == "exif":
            exif_metadata[key] = val
        elif group == "perceptual_hash" and key == "phash_dct_64":
            phash_value = val
        elif group == "pdf_metadata":
            pdf_metadata[key] = val
        elif group == "pdf_structure":
            pdf_structure[key] = val

    # Build cautious summaries without inventing probabilities
    dummy_output = AnalysisOutput(
        analyzer_name=run_info.analyzer_name,
        analyzer_version=run_info.analyzer_version,
        tool_versions=run_info.tool_versions,
        status=run_info.status if run_info.status != "running" else "partial",
    )
    summary_public, summary_technical = _build_summaries(evidence_type, authenticity_label, dummy_output)
    limitations_note = (
        ANALYSIS_LIMITATIONS_NOTE_PDF if evidence_type == "pdf" else ANALYSIS_LIMITATIONS_NOTE_IMAGE
    )

    return EvidenceAnalysisResponse(
        evidence_id=evidence_id,
        evidence_type=evidence_type,
        mode=mode,
        run=run_info,
        integrity_status=integrity_status,
        authenticity_label=authenticity_label,
        summary_public=summary_public,
        summary_technical=summary_technical,
        limitations_note=limitations_note,
        image_properties=image_properties,
        exif_metadata=exif_metadata,
        phash=phash_value,
        phash_note=PHASH_DISTINCTION_NOTE if phash_value else None,
        pdf_metadata=pdf_metadata,
        pdf_structure=pdf_structure,
        artifacts=artifacts,
        findings=findings,
        metadata_entries=metadata_items if mode == "professional" else [],
    )


# Backward-compatible aliases for Milestone 3 callers
run_image_analysis = run_evidence_analysis
get_latest_image_analysis = get_latest_evidence_analysis


def get_artifact_download_target(settings: Settings, artifact_id: str) -> tuple[Path, str]:
    """Return validated artifact file path and MIME type for safe serving."""
    conn = get_connection(settings.db_path)
    try:
        row = conn.execute(
            "SELECT file_path, mime_type FROM derived_artifacts WHERE id = ?;",
            (artifact_id,),
        ).fetchone()
        if row is None:
            raise AppError(
                status_code=404,
                code="ARTIFACT_NOT_FOUND",
                message="Derived artifact not found.",
            )
        artifact_filename = str(row["file_path"])
        mime_type = str(row["mime_type"])
    finally:
        conn.close()

    artifact_path = resolve_artifact_path(settings, artifact_filename)
    if not artifact_path.is_file():
        raise AppError(
            status_code=404,
            code="ARTIFACT_FILE_MISSING",
            message="Derived artifact file is missing from local storage.",
        )
    return artifact_path, mime_type
