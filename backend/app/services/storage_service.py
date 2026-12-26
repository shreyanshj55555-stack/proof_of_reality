"""Safe local Evidence Vault storage with streaming SHA-256 hashing.

Security notes:
- Uploaded user filenames are NEVER used as filesystem paths.
- Files are saved under server-generated UUID filenames inside storage/vault/.
- Read-only permissions are applied as a protective measure, NOT absolute immutability
  (a local OS administrator can change permissions or alter files).
- Absolute filesystem paths are never exposed in API responses.
"""

from __future__ import annotations

import hashlib
import os
import stat
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from fastapi import UploadFile

from app.analyzers.file_type import (
    DetectedFileInfo,
    sniff_file_signature,
    validate_file_content,
)
from app.config import Settings
from app.schemas.common import AppError, EvidenceType

HASH_CHUNK_SIZE = 64 * 1024  # 64 KB chunks for low memory usage
SIGNATURE_READ_SIZE = 32


@dataclass(frozen=True)
class StoredFileResult:
    evidence_id: str
    vault_filename: str  # relative filename stored in SQLite vault_path column
    file_size_bytes: int
    sha256: str
    detected: DetectedFileInfo


def compute_file_sha256(path: Path) -> str:
    """Compute SHA-256 digest of a file on disk using streaming 64 KB reads."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(HASH_CHUNK_SIZE)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def resolve_vault_path(settings: Settings, vault_filename: str) -> Path:
    """Resolve a vault filename safely while blocking any path traversal attempts."""
    if not vault_filename or "/" in vault_filename or "\\" in vault_filename or ".." in vault_filename:
        raise AppError(
            status_code=400,
            code="INVALID_VAULT_REFERENCE",
            message="Invalid evidence storage reference.",
        )
    vault_root = settings.vault_dir.resolve()
    candidate = (vault_root / vault_filename).resolve()
    try:
        candidate.relative_to(vault_root)
    except ValueError as exc:
        raise AppError(
            status_code=400,
            code="INVALID_VAULT_REFERENCE",
            message="Evidence storage reference escapes the vault directory.",
        ) from exc
    return candidate


def _mark_read_only(path: Path) -> None:
    """Apply read-only permissions as a protective measure (best-effort on Windows)."""
    try:
        os.chmod(path, stat.S_IREAD)
    except OSError:
        # Non-fatal; SHA-256 re-verification remains the primary integrity check.
        pass


def _safe_unlink(path: Path) -> None:
    """Remove a temporary/failed file even if read-only permissions were set."""
    if not path.exists():
        return
    try:
        os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
    except OSError:
        pass
    try:
        path.unlink()
    except OSError:
        pass


async def stream_validate_and_store(
    upload: UploadFile,
    declared_family: EvidenceType,
    settings: Settings,
) -> StoredFileResult:
    """Stream upload to staging, hash bytes, validate signature + content, move to vault."""
    settings.ensure_storage_dirs()

    evidence_id = str(uuid4())
    staging_path = settings.vault_dir / f".staging-{evidence_id}.tmp"
    final_path: Path | None = None

    # Use the tighter limit immediately when the declared extension is an image
    hard_limit = (
        settings.limits.max_image_bytes
        if declared_family == "image"
        else settings.limits.max_pdf_bytes
    )

    digest = hashlib.sha256()
    total_bytes = 0
    header = bytearray()

    try:
        with staging_path.open("wb") as out:
            while True:
                chunk = await upload.read(HASH_CHUNK_SIZE)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > hard_limit:
                    raise AppError(
                        status_code=413,
                        code="FILE_TOO_LARGE",
                        message=(
                            f"Uploaded file exceeds the maximum allowed size "
                            f"for {declared_family} files ({hard_limit // (1024 * 1024)} MB)."
                        ),
                        details={"max_bytes": hard_limit},
                    )
                if len(header) < SIGNATURE_READ_SIZE:
                    needed = SIGNATURE_READ_SIZE - len(header)
                    header.extend(chunk[:needed])
                digest.update(chunk)
                out.write(chunk)

        if total_bytes == 0:
            raise AppError(
                status_code=400,
                code="EMPTY_FILE",
                message="The uploaded file is empty (0 bytes).",
            )

        detected = sniff_file_signature(bytes(header))
        if detected is None:
            raise AppError(
                status_code=415,
                code="UNSUPPORTED_FILE_TYPE",
                message=(
                    "File signature does not match a supported JPEG, PNG, WebP, TIFF image "
                    "or PDF document."
                ),
            )

        # Reject cross-family spoofing (e.g., valid PDF renamed .jpg or valid image renamed .pdf)
        if detected.evidence_type != declared_family:
            raise AppError(
                status_code=415,
                code="TYPE_MISMATCH",
                message=(
                    f"File extension suggests '{declared_family}', but the actual file "
                    f"signature is '{detected.detected_mime}'."
                ),
                details={
                    "declared_family": declared_family,
                    "detected_mime": detected.detected_mime,
                },
            )

        # Enforce exact per-detected-type size limit
        type_limit = (
            settings.limits.max_image_bytes
            if detected.evidence_type == "image"
            else settings.limits.max_pdf_bytes
        )
        if total_bytes > type_limit:
            raise AppError(
                status_code=413,
                code="FILE_TOO_LARGE",
                message=(
                    f"Uploaded {detected.evidence_type} exceeds the maximum allowed size "
                    f"({type_limit // (1024 * 1024)} MB)."
                ),
                details={"max_bytes": type_limit},
            )

        # Validate real file structure / content safely (Pillow or PyMuPDF)
        validate_file_content(
            staging_path,
            detected,
            max_image_pixels=settings.limits.max_image_pixels,
        )

        # Save using server-generated UUID filename and detected canonical extension
        vault_filename = f"{evidence_id}{detected.canonical_extension}"
        final_path = resolve_vault_path(settings, vault_filename)
        os.replace(staging_path, final_path)
        _mark_read_only(final_path)

        return StoredFileResult(
            evidence_id=evidence_id,
            vault_filename=vault_filename,
            file_size_bytes=total_bytes,
            sha256=digest.hexdigest(),
            detected=detected,
        )
    except Exception:
        _safe_unlink(staging_path)
        if final_path is not None:
            _safe_unlink(final_path)
        raise


def remove_vault_file_safely(settings: Settings, vault_filename: str) -> None:
    """Cleanup helper if database registration fails after storing a file."""
    try:
        path = resolve_vault_path(settings, vault_filename)
    except AppError:
        return
    _safe_unlink(path)


def resolve_artifact_path(settings: Settings, artifact_filename: str) -> Path:
    """Resolve a derived artifact filename safely inside storage/artifacts/."""
    if not artifact_filename or "/" in artifact_filename or "\\" in artifact_filename or ".." in artifact_filename:
        raise AppError(
            status_code=400,
            code="INVALID_ARTIFACT_REFERENCE",
            message="Invalid derived artifact reference.",
        )
    artifacts_root = settings.artifacts_dir.resolve()
    candidate = (artifacts_root / artifact_filename).resolve()
    try:
        candidate.relative_to(artifacts_root)
    except ValueError as exc:
        raise AppError(
            status_code=400,
            code="INVALID_ARTIFACT_REFERENCE",
            message="Derived artifact reference escapes the artifacts directory.",
        ) from exc
    return candidate


def remove_artifact_file_safely(settings: Settings, artifact_filename: str) -> None:
    """Cleanup helper if database registration fails after generating a derived artifact."""
    try:
        path = resolve_artifact_path(settings, artifact_filename)
    except AppError:
        return
    _safe_unlink(path)
