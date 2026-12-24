"""Safe filename sanitization, magic-byte signature detection, and content validation.

Note: This module validates uploaded files during intake ONLY (Milestone 2).
It does NOT perform forensic authenticity analysis (Milestones 3-4).
Browser-supplied Content-Type / MIME headers are intentionally ignored.
"""

from __future__ import annotations

import re
import warnings
from dataclasses import dataclass
from pathlib import Path

import pymupdf
from PIL import Image, UnidentifiedImageError

from app.schemas.common import AppError, EvidenceType

ALLOWED_IMAGE_EXTENSIONS = frozenset({".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff"})
ALLOWED_PDF_EXTENSIONS = frozenset({".pdf"})
ALLOWED_EXTENSIONS = ALLOWED_IMAGE_EXTENSIONS | ALLOWED_PDF_EXTENSIONS

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]+")
_MAX_DISPLAY_FILENAME_LEN = 255


@dataclass(frozen=True)
class DetectedFileInfo:
    evidence_type: EvidenceType
    detected_mime: str
    canonical_extension: str
    format_name: str


def sanitize_display_filename(raw_name: str | None) -> str:
    """Sanitize a user-supplied filename for display storage in SQLite only.

    The result is NEVER used as a filesystem path.
    """
    if not raw_name:
        return "unnamed_file"
    # Strip both POSIX and Windows directory components
    cleaned = raw_name.replace("\\", "/").split("/")[-1]
    cleaned = _CONTROL_CHARS_RE.sub("", cleaned).strip()
    # Avoid reserved dot names
    if cleaned in {"", ".", ".."}:
        return "unnamed_file"
    if len(cleaned) > _MAX_DISPLAY_FILENAME_LEN:
        suffix = Path(cleaned).suffix[:16]
        stem_budget = _MAX_DISPLAY_FILENAME_LEN - len(suffix)
        cleaned = f"{cleaned[:stem_budget]}{suffix}"
    return cleaned


def extract_declared_extension(sanitized_filename: str) -> str:
    """Return normalized lowercase extension (including leading dot) or empty string."""
    return Path(sanitized_filename).suffix.lower()


def validate_declared_extension(declared_extension: str) -> EvidenceType:
    """Reject extensions outside the MVP allowlist before writing large files."""
    if declared_extension in ALLOWED_IMAGE_EXTENSIONS:
        return "image"
    if declared_extension in ALLOWED_PDF_EXTENSIONS:
        return "pdf"
    raise AppError(
        status_code=415,
        code="UNSUPPORTED_FILE_TYPE",
        message="Only JPEG, PNG, WebP, TIFF images and PDF files are supported.",
        details={"declared_extension": declared_extension or "(none)"},
    )


def sniff_file_signature(header: bytes) -> DetectedFileInfo | None:
    """Inspect magic bytes from the start of a file (ignores extensions and MIME headers)."""
    if len(header) >= 3 and header.startswith(b"\xff\xd8\xff"):
        return DetectedFileInfo(
            evidence_type="image",
            detected_mime="image/jpeg",
            canonical_extension=".jpg",
            format_name="JPEG",
        )
    if len(header) >= 8 and header.startswith(b"\x89PNG\r\n\x1a\n"):
        return DetectedFileInfo(
            evidence_type="image",
            detected_mime="image/png",
            canonical_extension=".png",
            format_name="PNG",
        )
    if len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WEBP":
        return DetectedFileInfo(
            evidence_type="image",
            detected_mime="image/webp",
            canonical_extension=".webp",
            format_name="WEBP",
        )
    if len(header) >= 4 and (header.startswith(b"II*\x00") or header.startswith(b"MM\x00*")):
        return DetectedFileInfo(
            evidence_type="image",
            detected_mime="image/tiff",
            canonical_extension=".tiff",
            format_name="TIFF",
        )
    if len(header) >= 5 and header.startswith(b"%PDF-"):
        return DetectedFileInfo(
            evidence_type="pdf",
            detected_mime="application/pdf",
            canonical_extension=".pdf",
            format_name="PDF",
        )
    return None


def validate_file_content(
    file_path: Path,
    detected: DetectedFileInfo,
    max_image_pixels: int,
) -> None:
    """Validate that the actual bytes parse cleanly as the detected image or PDF type."""
    if detected.evidence_type == "image":
        _validate_image_content(file_path, detected, max_image_pixels)
    elif detected.evidence_type == "pdf":
        _validate_pdf_content(file_path)


def _validate_image_content(
    file_path: Path,
    detected: DetectedFileInfo,
    max_image_pixels: int,
) -> None:
    """Safely validate image structure and decoded pixel limits using Pillow."""
    previous_limit = Image.MAX_IMAGE_PIXELS
    Image.MAX_IMAGE_PIXELS = max_image_pixels
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with file_path.open("rb") as handle:
                with Image.open(handle) as img:
                    width, height = img.size
                    if width <= 0 or height <= 0:
                        raise AppError(
                            status_code=415,
                            code="MALFORMED_FILE",
                            message="The uploaded image has invalid dimensions.",
                        )
                    if width * height > max_image_pixels:
                        raise AppError(
                            status_code=413,
                            code="IMAGE_PIXEL_LIMIT_EXCEEDED",
                            message=(
                                f"Image dimensions ({width}x{height}) exceed the configured "
                                f"pixel limit ({max_image_pixels:,} pixels)."
                            ),
                        )
                    actual_format = (img.format or "").upper()
                    if actual_format != detected.format_name:
                        raise AppError(
                            status_code=415,
                            code="MALFORMED_FILE",
                            message="Image header and parsed image format do not match.",
                        )
                    img.verify()
    except AppError:
        raise
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise AppError(
            status_code=413,
            code="IMAGE_PIXEL_LIMIT_EXCEEDED",
            message="The uploaded image exceeds the safe decoded pixel limit.",
            details={"reason": str(exc)},
        ) from exc
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
        raise AppError(
            status_code=415,
            code="MALFORMED_FILE",
            message="The uploaded file could not be validated as a supported image.",
            details={"reason": "Image structure validation failed."},
        ) from exc
    finally:
        Image.MAX_IMAGE_PIXELS = previous_limit


def _validate_pdf_content(file_path: Path) -> None:
    """Safely validate PDF structure using PyMuPDF without rendering or executing active content."""
    doc = None
    try:
        # Read via Python stream so MuPDF never holds a lingering Windows file lock on failure.
        pdf_bytes = file_path.read_bytes()
        doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
        if not doc.is_pdf:
            raise AppError(
                status_code=415,
                code="MALFORMED_FILE",
                message="The uploaded file is not a valid PDF document.",
            )
        # Encrypted PDFs are structurally valid PDFs; otherwise require at least one readable page
        if not doc.needs_pass and doc.page_count < 1:
            raise AppError(
                status_code=415,
                code="MALFORMED_FILE",
                message="The uploaded PDF contains no readable pages.",
            )
    except AppError:
        raise
    except Exception as exc:
        raise AppError(
            status_code=415,
            code="MALFORMED_FILE",
            message="The uploaded file could not be validated as a readable PDF.",
            details={"reason": "PDF structure validation failed."},
        ) from exc
    finally:
        if doc is not None:
            doc.close()
