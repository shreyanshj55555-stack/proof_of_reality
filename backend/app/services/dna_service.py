"""Evidence DNA service: registration, SHA-256 verification, and tamper-evident custody log.

Important limitations documented clearly in every relevant response:
- SHA-256 verifies byte-for-byte integrity relative to the fingerprint recorded at intake.
  It does NOT prove authenticity (whether the file was edited before upload) or truthfulness.
- The evidence_events hash chain is TAMPER-EVIDENT, not tamper-proof. A local administrator
  with access to the SQLite database and vault files could alter records and recompute hashes.
- Read-only permissions on vault files are a protective measure, not absolute immutability.
- This local application does not claim a legally guaranteed chain of custody.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.config import Settings
from app.db.database import get_connection
from app.schemas.common import AppError, EvidenceType, IntegrityStatus, Mode
from app.schemas.evidence import (
    AuthenticityPillar,
    CustodyEvent,
    CustodyHistoryResponse,
    EvidenceDetailResponse,
    EvidenceIngestResponse,
    EvidenceListResponse,
    EvidenceSummary,
    IntegrityPillar,
    IntegrityVerificationResponse,
    PillarsBlock,
    TruthfulnessPillar,
)
from app.services.storage_service import StoredFileResult, compute_file_sha256, resolve_vault_path

FINGERPRINT_EXPLANATION = (
    "A SHA-256 fingerprint is a unique 64-character summary calculated from the exact bytes "
    "of the uploaded file. If even one bit changes later, recalculating the fingerprint "
    "produces a completely different value. This checks file integrity after upload only; "
    "it does NOT prove who created the file, whether it was edited before upload, or whether "
    "any claim about the file is true."
)

INTEGRITY_SCOPE_NOTE = (
    "Matches are relative to the SHA-256 hash recorded at intake. Read-only vault permissions "
    "are a protective measure, not absolute immutability. This system does not claim a legally "
    "guaranteed chain of custody."
)

TRUTHFULNESS_NOTE = (
    "Automated file forensics cannot determine whether the real-world claim associated with "
    "this file is true. Corroboration with external sources and human judgment are required."
)

AUDIT_CHAIN_LIMITATION = (
    "This custody log uses a hash chain and is tamper-evident, not tamper-proof. "
    "A local administrator with database and file access may be able to alter records "
    "and recompute the chain. This does not represent a legally guaranteed chain of custody."
)

AUTHENTICITY_NOT_ANALYZED = (
    "Forensic content and metadata analysis have not been run on this file yet "
    "(planned for Milestones 3–4). No authenticity conclusion is made."
)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def compute_event_hash(
    *,
    evidence_id: str,
    event_type: str,
    actor: str,
    summary: str,
    details_json: str,
    prev_event_hash: str | None,
    created_at: str,
) -> str:
    """Calculate canonical SHA-256 hash chaining this custody event to the previous one."""
    payload = {
        "evidence_id": evidence_id,
        "event_type": event_type,
        "actor": actor,
        "summary": summary,
        "details_json": details_json,
        "prev_event_hash": prev_event_hash,
        "created_at": created_at,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def _append_event(
    conn: sqlite3.Connection,
    *,
    evidence_id: str,
    event_type: str,
    summary: str,
    details: dict[str, Any] | None = None,
    actor: str = "local_user",
    created_at: str | None = None,
) -> CustodyEvent:
    ts = created_at or utc_now_iso()
    details_json = json.dumps(details or {}, sort_keys=True, separators=(",", ":"))

    last_row = conn.execute(
        "SELECT event_hash FROM evidence_events WHERE evidence_id = ? ORDER BY id DESC LIMIT 1;",
        (evidence_id,),
    ).fetchone()
    prev_hash = str(last_row["event_hash"]) if last_row else None

    event_hash = compute_event_hash(
        evidence_id=evidence_id,
        event_type=event_type,
        actor=actor,
        summary=summary,
        details_json=details_json,
        prev_event_hash=prev_hash,
        created_at=ts,
    )

    cursor = conn.execute(
        """
        INSERT INTO evidence_events (
            evidence_id, event_type, actor, summary, details_json,
            prev_event_hash, event_hash, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?);
        """,
        (evidence_id, event_type, actor, summary, details_json, prev_hash, event_hash, ts),
    )
    event_id = int(cursor.lastrowid)
    return CustodyEvent(
        id=event_id,
        evidence_id=evidence_id,
        event_type=event_type,
        actor=actor,
        summary=summary,
        details=details or {},
        prev_event_hash=prev_hash,
        event_hash=event_hash,
        created_at=ts,
    )


def verify_event_chain(rows: list[sqlite3.Row]) -> bool:
    """Verify hash-chain continuity across an ordered list of evidence_events rows."""
    expected_prev: str | None = None
    for row in rows:
        if row["prev_event_hash"] != expected_prev:
            return False
        recomputed = compute_event_hash(
            evidence_id=str(row["evidence_id"]),
            event_type=str(row["event_type"]),
            actor=str(row["actor"]),
            summary=str(row["summary"]),
            details_json=str(row["details_json"]),
            prev_event_hash=row["prev_event_hash"],
            created_at=str(row["created_at"]),
        )
        if recomputed != str(row["event_hash"]):
            return False
        expected_prev = str(row["event_hash"])
    return True


def _row_to_summary(row: sqlite3.Row) -> EvidenceSummary:
    return EvidenceSummary(
        id=str(row["id"]),
        case_id=str(row["case_id"]) if row["case_id"] else None,
        mode=row["mode"],
        original_filename=str(row["original_filename"]),
        declared_extension=str(row["declared_extension"]),
        detected_mime=str(row["detected_mime"]),
        evidence_type=row["evidence_type"],
        file_size_bytes=int(row["file_size_bytes"]),
        sha256=str(row["sha256"]),
        integrity_status=row["integrity_status"],
        authenticity_label=row["authenticity_label"],
        notes=str(row["notes"] or ""),
        last_verified_at=str(row["last_verified_at"]) if row["last_verified_at"] else None,
        ingested_at=str(row["ingested_at"]),
    )


def _find_matching_ids(conn: sqlite3.Connection, sha256: str, exclude_id: str) -> list[str]:
    rows = conn.execute(
        "SELECT id FROM evidence_items WHERE sha256 = ? AND id <> ? ORDER BY ingested_at ASC;",
        (sha256, exclude_id),
    ).fetchall()
    return [str(r["id"]) for r in rows]


def _integrity_explanation(status: IntegrityStatus) -> str:
    if status == "verified_match":
        return (
            "The stored file bytes currently match the SHA-256 fingerprint recorded at intake."
        )
    if status == "mismatch_detected":
        return (
            "INTEGRITY MISMATCH: the stored file bytes do not match the SHA-256 fingerprint "
            "recorded at intake (or the file could not be read from the vault)."
        )
    return (
        "SHA-256 fingerprint was calculated during intake and stored for future verification. "
        "Run Verify Integrity to re-hash the stored vault copy."
    )


def _authenticity_explanation(label: str) -> str:
    if label == "no_technical_anomalies_observed":
        return (
            "Local technical checks ran with no unusual anomalies observed. "
            "This does NOT prove the file is authentic or that any claim about it is true."
        )
    if label == "informational_notes_only":
        return (
            "Local image inspection completed with informational notes only "
            "(for example, missing EXIF metadata or ELA preview). Missing metadata alone "
            "never proves manipulation."
        )
    if label == "review_recommended":
        return (
            "One or more technical signals (such as out-of-order timestamps) merit human review. "
            "Benign causes are possible; this is not a fake/real verdict."
        )
    if label == "inconclusive":
        return (
            "Technical checks could not be completed or were inconclusive. "
            "No authenticity conclusion is made."
        )
    return AUTHENTICITY_NOT_ANALYZED


def register_evidence(
    settings: Settings,
    *,
    stored: StoredFileResult,
    original_filename: str,
    declared_extension: str,
    mode: Mode,
    notes: str,
) -> EvidenceIngestResponse:
    """Persist evidence metadata and append the initial INGESTED custody event."""
    now = utc_now_iso()
    clean_notes = notes.strip()[:2000]

    conn = get_connection(settings.db_path)
    try:
        conn.execute(
            """
            INSERT INTO evidence_items (
                id, case_id, mode, original_filename, declared_extension,
                detected_mime, evidence_type, file_size_bytes, sha256,
                vault_path, notes, integrity_status, authenticity_label,
                last_verified_at, ingested_at
            ) VALUES (?, NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'matched_at_ingest', 'not_analyzed', NULL, ?);
            """,
            (
                stored.evidence_id,
                mode,
                original_filename,
                declared_extension,
                stored.detected.detected_mime,
                stored.detected.evidence_type,
                stored.file_size_bytes,
                stored.sha256,
                stored.vault_filename,
                clean_notes,
                now,
            ),
        )

        matching_ids = _find_matching_ids(conn, stored.sha256, stored.evidence_id)

        _append_event(
            conn,
            evidence_id=stored.evidence_id,
            event_type="INGESTED",
            actor="local_user",
            summary="Evidence registered in local vault and SHA-256 fingerprint recorded.",
            details={
                "mode": mode,
                "original_filename": original_filename,
                "declared_extension": declared_extension,
                "detected_mime": stored.detected.detected_mime,
                "evidence_type": stored.detected.evidence_type,
                "file_size_bytes": stored.file_size_bytes,
                "sha256": stored.sha256,
                "matching_evidence_count": len(matching_ids),
            },
            created_at=now,
        )
        conn.commit()
    finally:
        conn.close()

    return EvidenceIngestResponse(
        id=stored.evidence_id,
        case_id=None,
        mode=mode,
        original_filename=original_filename,
        declared_extension=declared_extension,
        detected_mime=stored.detected.detected_mime,
        evidence_type=stored.detected.evidence_type,
        file_size_bytes=stored.file_size_bytes,
        sha256=stored.sha256,
        integrity_status="matched_at_ingest",
        authenticity_label="not_analyzed",
        notes=clean_notes,
        last_verified_at=None,
        ingested_at=now,
        upload_status="registered",
        matching_evidence_ids=matching_ids,
        fingerprint_explanation=FINGERPRINT_EXPLANATION,
        truthfulness_note=TRUTHFULNESS_NOTE,
        integrity_scope_note=INTEGRITY_SCOPE_NOTE,
    )


def list_evidence(
    settings: Settings,
    *,
    mode: Mode | None = None,
    evidence_type: EvidenceType | None = None,
    sha256: str | None = None,
    q: str | None = None,
    limit: int = 25,
    offset: int = 0,
) -> EvidenceListResponse:
    clauses: list[str] = []
    params: list[Any] = []

    if mode:
        clauses.append("mode = ?")
        params.append(mode)
    if evidence_type:
        clauses.append("evidence_type = ?")
        params.append(evidence_type)
    if sha256:
        clauses.append("sha256 = ?")
        params.append(sha256.strip().lower())
    if q:
        clauses.append("original_filename LIKE ?")
        params.append(f"%{q.strip()}%")

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

    conn = get_connection(settings.db_path)
    try:
        total_row = conn.execute(
            f"SELECT COUNT(*) AS count FROM evidence_items {where_sql};",
            params,
        ).fetchone()
        total = int(total_row["count"]) if total_row else 0

        rows = conn.execute(
            f"""
            SELECT * FROM evidence_items
            {where_sql}
            ORDER BY ingested_at DESC, rowid DESC
            LIMIT ? OFFSET ?;
            """,
            [*params, limit, offset],
        ).fetchall()
    finally:
        conn.close()

    return EvidenceListResponse(
        items=[_row_to_summary(row) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


def _fetch_evidence_row(conn: sqlite3.Connection, evidence_id: str) -> sqlite3.Row:
    row = conn.execute(
        "SELECT * FROM evidence_items WHERE id = ?;",
        (evidence_id,),
    ).fetchone()
    if row is None:
        raise AppError(
            status_code=404,
            code="EVIDENCE_NOT_FOUND",
            message="Evidence record not found.",
        )
    return row


def get_evidence_detail(settings: Settings, evidence_id: str) -> EvidenceDetailResponse:
    conn = get_connection(settings.db_path)
    try:
        row = _fetch_evidence_row(conn, evidence_id)
        summary = _row_to_summary(row)
        matching_ids = _find_matching_ids(conn, summary.sha256, summary.id)
    finally:
        conn.close()

    return EvidenceDetailResponse(
        **summary.model_dump(),
        pillars=PillarsBlock(
            integrity=IntegrityPillar(
                status=summary.integrity_status,
                explanation=_integrity_explanation(summary.integrity_status),
                last_verified_at=summary.last_verified_at,
                scope_note=INTEGRITY_SCOPE_NOTE,
            ),
            authenticity_signals=AuthenticityPillar(
                label=summary.authenticity_label,
                explanation=_authenticity_explanation(summary.authenticity_label),
            ),
            truthfulness=TruthfulnessPillar(explanation=TRUTHFULNESS_NOTE),
        ),
        fingerprint_explanation=FINGERPRINT_EXPLANATION,
        matching_evidence_ids=matching_ids,
    )


def verify_evidence_integrity(
    settings: Settings,
    evidence_id: str,
) -> IntegrityVerificationResponse:
    """Recalculate SHA-256 from stored vault bytes, flag mismatches, and append custody event."""
    now = utc_now_iso()
    conn = get_connection(settings.db_path)
    try:
        row = _fetch_evidence_row(conn, evidence_id)
        recorded_sha256 = str(row["sha256"])
        vault_filename = str(row["vault_path"])

        current_sha256: str | None = None
        missing_or_unreadable = False
        reason: str | None = None

        try:
            vault_file = resolve_vault_path(settings, vault_filename)
            if not vault_file.is_file():
                missing_or_unreadable = True
                reason = "Stored evidence file is missing from the local vault."
            else:
                current_sha256 = compute_file_sha256(vault_file)
        except AppError as exc:
            missing_or_unreadable = True
            reason = exc.message
        except OSError:
            missing_or_unreadable = True
            reason = "Stored evidence file could not be read from the local vault."

        matches = (not missing_or_unreadable) and (current_sha256 == recorded_sha256)
        new_status: IntegrityStatus = "verified_match" if matches else "mismatch_detected"

        conn.execute(
            """
            UPDATE evidence_items
            SET integrity_status = ?, last_verified_at = ?
            WHERE id = ?;
            """,
            (new_status, now, evidence_id),
        )

        if matches:
            event_type = "INTEGRITY_VERIFIED"
            summary = "Recalculated SHA-256 matches the recorded intake fingerprint."
            message = (
                "Integrity verified: stored file bytes match the SHA-256 fingerprint "
                "recorded at intake. This does not prove authenticity or truthfulness."
            )
            details: dict[str, Any] = {
                "recorded_sha256": recorded_sha256,
                "current_sha256": current_sha256,
                "matches": True,
            }
        else:
            event_type = "INTEGRITY_MISMATCH"
            summary = reason or "Recalculated SHA-256 does NOT match the recorded intake fingerprint."
            message = (
                reason
                or (
                    "Integrity mismatch detected: stored file bytes differ from the "
                    "SHA-256 fingerprint recorded at intake."
                )
            )
            details = {
                "recorded_sha256": recorded_sha256,
                "current_sha256": current_sha256,
                "matches": False,
                "reason": reason or "sha256_mismatch",
            }

        _append_event(
            conn,
            evidence_id=evidence_id,
            event_type=event_type,
            actor="local_user",
            summary=summary,
            details=details,
            created_at=now,
        )

        event_rows = conn.execute(
            "SELECT * FROM evidence_events WHERE evidence_id = ? ORDER BY id ASC;",
            (evidence_id,),
        ).fetchall()
        chain_valid = verify_event_chain(event_rows)
        conn.commit()
    finally:
        conn.close()

    return IntegrityVerificationResponse(
        evidence_id=evidence_id,
        recorded_sha256=recorded_sha256,
        current_sha256=current_sha256,
        matches=matches,
        integrity_status=new_status,
        dna_chain_valid=chain_valid,
        verified_at=now,
        message=message,
        scope_note=INTEGRITY_SCOPE_NOTE,
    )


def get_evidence_history(settings: Settings, evidence_id: str) -> CustodyHistoryResponse:
    conn = get_connection(settings.db_path)
    try:
        _fetch_evidence_row(conn, evidence_id)
        rows = conn.execute(
            "SELECT * FROM evidence_events WHERE evidence_id = ? ORDER BY id ASC;",
            (evidence_id,),
        ).fetchall()
    finally:
        conn.close()

    chain_valid = verify_event_chain(rows)
    items = [
        CustodyEvent(
            id=int(row["id"]),
            evidence_id=str(row["evidence_id"]),
            event_type=str(row["event_type"]),
            actor=str(row["actor"]),
            summary=str(row["summary"]),
            details=json.loads(str(row["details_json"] or "{}")),
            prev_event_hash=str(row["prev_event_hash"]) if row["prev_event_hash"] else None,
            event_hash=str(row["event_hash"]),
            created_at=str(row["created_at"]),
        )
        for row in rows
    ]
    return CustodyHistoryResponse(
        evidence_id=evidence_id,
        chain_valid=chain_valid,
        limitation_note=AUDIT_CHAIN_LIMITATION,
        items=items,
    )


def add_custody_note(
    settings: Settings,
    evidence_id: str,
    summary: str,
    details: dict[str, Any] | None = None,
) -> CustodyEvent:
    cleaned_summary = summary.strip()
    if not cleaned_summary:
        raise AppError(
            status_code=400,
            code="EMPTY_NOTE",
            message="Custody note summary cannot be empty.",
        )

    conn = get_connection(settings.db_path)
    try:
        _fetch_evidence_row(conn, evidence_id)
        event = _append_event(
            conn,
            evidence_id=evidence_id,
            event_type="ANALYST_NOTE",
            actor="local_user",
            summary=cleaned_summary,
            details=details or {},
        )
        conn.commit()
    finally:
        conn.close()
    return event


def get_download_target(settings: Settings, evidence_id: str) -> tuple[Path, str, str]:
    """Return validated vault path, sanitized filename, and detected MIME type."""
    conn = get_connection(settings.db_path)
    try:
        row = _fetch_evidence_row(conn, evidence_id)
        vault_filename = str(row["vault_path"])
        display_name = str(row["original_filename"])
        detected_mime = str(row["detected_mime"])
    finally:
        conn.close()

    file_path = resolve_vault_path(settings, vault_filename)
    if not file_path.is_file():
        raise AppError(
            status_code=404,
            code="VAULT_FILE_MISSING",
            message="The stored evidence file is no longer available in the local vault.",
        )
    return file_path, display_name, detected_mime
