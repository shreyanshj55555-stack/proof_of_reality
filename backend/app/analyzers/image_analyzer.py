"""Image forensic analyzer (Milestone 3: Reality Check — Images).

Uses Pillow, OpenCV, and NumPy only — lightweight for an 8 GB RAM Windows laptop,
no GPU, no paid APIs, no cloud AI. Never modifies original evidence files.
"""

from __future__ import annotations

import io
import math
import warnings
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import cv2
import numpy as np
from PIL import ExifTags, Image, ImageChops, UnidentifiedImageError

from app.analyzers.base import (
    AnalysisOutput,
    ArtifactDraft,
    FindingDraft,
    MetadataDraft,
)
from app.analyzers.phash import compute_phash

ANALYZER_NAME = "image_analyzer"
ANALYZER_VERSION = "0.1.0"

# Keep ELA memory footprint safe on 8 GB RAM laptops
ELA_QUALITY = 90
ELA_MAX_SIDE_PX = 1600
ELA_MIN_SCALE_FACTOR = 1.0
ELA_MAX_SCALE_FACTOR = 20.0
MAX_METADATA_VALUE_LEN = 500
EXIF_IFD_TAG = 0x8769  # Standard Exif sub-IFD pointer

KEY_EXIF_FIELDS = {
    "Make",
    "Model",
    "Software",
    "Orientation",
    "DateTime",
    "DateTimeOriginal",
    "DateTimeDigitized",
    "LensModel",
    "Artist",
    "Copyright",
    "ExifImageWidth",
    "ExifImageHeight",
}


def _safe_stringify(value: Any) -> str:
    """Convert EXIF values cleanly to bounded display strings."""
    if isinstance(value, bytes):
        text = value.decode("utf-8", errors="replace").replace("\x00", "").strip()
        if not text:
            text = f"<{len(value)} bytes>"
    else:
        text = str(value).replace("\x00", "").strip()
    if len(text) > MAX_METADATA_VALUE_LEN:
        return f"{text[:MAX_METADATA_VALUE_LEN]}… [truncated]"
    return text


def _parse_exif_datetime(raw: str | None) -> datetime | None:
    if not raw:
        return None
    for fmt in ("%Y:%m:%d %H:%M:%S", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(raw.strip(), fmt)
        except ValueError:
            continue
    return None


def _compute_aspect_ratio_label(width: int, height: int) -> str:
    if width <= 0 or height <= 0:
        return "unknown"
    divisor = math.gcd(width, height)
    return f"{width // divisor}:{height // divisor} ({width / height:.3f})"


def _extract_exif_dict(image: Image.Image) -> tuple[dict[str, str], str | None]:
    """Safely extract readable EXIF tags (including Exif sub-IFD) via Pillow."""
    extracted: dict[str, str] = {}
    try:
        exif = image.getexif()
        if not exif:
            return extracted, None

        for tag_id, value in exif.items():
            if tag_id == EXIF_IFD_TAG:
                continue
            tag_name = ExifTags.TAGS.get(tag_id, f"Tag_{tag_id}")
            extracted[str(tag_name)] = _safe_stringify(value)

        # Pull nested ExifIFD (DateTimeOriginal, DateTimeDigitized, LensModel, etc.)
        try:
            sub_ifd = exif.get_ifd(EXIF_IFD_TAG)
            if sub_ifd:
                for sub_id, sub_val in sub_ifd.items():
                    sub_name = ExifTags.TAGS.get(sub_id, f"ExifTag_{sub_id}")
                    if sub_name not in extracted:
                        extracted[str(sub_name)] = _safe_stringify(sub_val)
        except Exception:
            # Malformed nested IFD should not abort the rest of metadata inspection
            return extracted, "Some nested EXIF fields could not be parsed cleanly."

        return extracted, None
    except Exception as exc:
        return extracted, f"EXIF metadata could not be parsed ({type(exc).__name__})."


def _extract_encoding_info(image: Image.Image, fmt: str) -> dict[str, str]:
    info_out: dict[str, str] = {}
    raw_info = image.info or {}

    if "dpi" in raw_info:
        info_out["dpi"] = _safe_stringify(raw_info["dpi"])
    if "compression" in raw_info:
        info_out["compression"] = _safe_stringify(raw_info["compression"])
    if "progressive" in raw_info:
        info_out["progressive_jpeg"] = str(bool(raw_info["progressive"]))
    if "interlace" in raw_info:
        info_out["interlaced"] = str(raw_info["interlace"])
    if "icc_profile" in raw_info and isinstance(raw_info["icc_profile"], (bytes, bytearray)):
        info_out["icc_profile_bytes"] = str(len(raw_info["icc_profile"]))
    if fmt == "JPEG" and "progressive" not in info_out:
        info_out["progressive_jpeg"] = "False"
    if fmt == "JPEG":
        info_out["compression_note"] = "Lossy JPEG encoding"
    elif fmt == "PNG":
        info_out["compression_note"] = "Lossless DEFLATE PNG encoding"
    elif fmt == "WEBP":
        info_out["compression_note"] = "WebP encoding (lossy or lossless)"
    elif fmt == "TIFF":
        info_out["compression_note"] = info_out.get("compression", "TIFF encoding")

    return info_out


def _generate_ela_artifact(
    image: Image.Image,
    artifacts_dir: Path,
) -> tuple[ArtifactDraft, dict[str, Any]]:
    """Create a derived ELA visualization PNG for JPEG images ONLY."""
    rgb = image.convert("RGB")
    original_size = rgb.size
    resized = False

    max_dim = max(rgb.size)
    if max_dim > ELA_MAX_SIDE_PX:
        scale = ELA_MAX_SIDE_PX / max_dim
        new_size = (max(1, int(rgb.width * scale)), max(1, int(rgb.height * scale)))
        rgb = rgb.resize(new_size, Image.Resampling.LANCZOS)
        resized = True

    buffer = io.BytesIO()
    rgb.save(buffer, format="JPEG", quality=ELA_QUALITY, optimize=False)
    buffer.seek(0)
    with Image.open(buffer) as resaved_img:
        resaved = resaved_img.convert("RGB")

    diff = ImageChops.difference(rgb, resaved)
    diff_array = np.asarray(diff, dtype=np.float32)

    max_diff = float(diff_array.max()) if diff_array.size else 0.0
    mean_diff = float(diff_array.mean()) if diff_array.size else 0.0

    if max_diff > 0:
        scale_factor = min(ELA_MAX_SCALE_FACTOR, max(ELA_MIN_SCALE_FACTOR, 255.0 / max_diff))
    else:
        scale_factor = 1.0

    enhanced = np.clip(diff_array * scale_factor, 0, 255).astype(np.uint8)
    ela_img = Image.fromarray(enhanced, mode="RGB")

    artifact_filename = f"{uuid4()}.png"
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    out_path = (artifacts_dir.resolve() / artifact_filename).resolve()
    out_path.relative_to(artifacts_dir.resolve())  # containment guard
    ela_img.save(out_path, format="PNG")

    caption = (
        f"Derived ELA visualization (JPEG re-save quality {ELA_QUALITY}, "
        f"brightness scale {scale_factor:.1f}x"
        + (f", downscaled from {original_size[0]}x{original_size[1]}" if resized else "")
        + "). Investigative aid only — NOT original evidence."
    )
    details = {
        "ela_quality": ELA_QUALITY,
        "scale_factor": round(scale_factor, 2),
        "max_channel_diff": round(max_diff, 2),
        "mean_channel_diff": round(mean_diff, 3),
        "downscaled_for_ela": resized,
        "ela_dimensions": f"{rgb.width}x{rgb.height}",
    }
    return (
        ArtifactDraft(
            artifact_type="ela_heatmap",
            vault_filename=artifact_filename,
            mime_type="image/png",
            caption=caption,
        ),
        details,
    )


class ImageAnalyzer:
    name = ANALYZER_NAME
    version = ANALYZER_VERSION
    supported_evidence_type = "image"

    def analyze(
        self,
        file_path: Path,
        artifacts_dir: Path,
        max_image_pixels: int,
    ) -> AnalysisOutput:
        tool_versions = {
            "pillow": getattr(Image, "__version__", None),
            "opencv": getattr(cv2, "__version__", None),
            "numpy": getattr(np, "__version__", None),
        }
        output = AnalysisOutput(
            analyzer_name=self.name,
            analyzer_version=self.version,
            tool_versions=tool_versions,
        )

        previous_limit = Image.MAX_IMAGE_PIXELS
        Image.MAX_IMAGE_PIXELS = max_image_pixels
        try:
            file_size_bytes = file_path.stat().st_size
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                with file_path.open("rb") as handle:
                    with Image.open(handle) as img:
                        width, height = img.size
                        if width * height > max_image_pixels:
                            output.status = "failed"
                            output.error_message = (
                                f"Image dimensions ({width}x{height}) exceed the configured "
                                f"decoded pixel limit ({max_image_pixels:,})."
                            )
                            output.findings.append(
                                FindingDraft(
                                    rule_id="IMG_PIXEL_LIMIT",
                                    test_name="Image pixel limit check",
                                    status="error",
                                    category="structure",
                                    severity="info",
                                    confidence="high",
                                    title_public="Image is too large to analyze safely",
                                    title_technical="Image exceeds configured MAX_IMAGE_PIXELS limit",
                                    observation_public=(
                                        f"This image is {width}×{height} pixels, which is above "
                                        "this app's safe local memory limit."
                                    ),
                                    observation_technical=(
                                        f"Decoded pixel count ({width * height:,}) exceeds "
                                        f"MAX_IMAGE_PIXELS ({max_image_pixels:,})."
                                    ),
                                    explanation=(
                                        "Large images are stopped before full pixel decoding to "
                                        "protect your computer from excessive RAM use or decompression bombs."
                                    ),
                                    benign_explanation="High-resolution camera originals or scanned posters can exceed local MVP limits.",
                                    limitations="Analysis could not proceed safely with the current limit.",
                                )
                            )
                            return output

                        fmt = (img.format or "UNKNOWN").upper()
                        color_mode = img.mode
                        aspect_ratio = _compute_aspect_ratio_label(width, height)
                        encoding_info = _extract_encoding_info(img, fmt)
                        exif_dict, exif_parse_note = _extract_exif_dict(img)

                        # Force decode safely within pixel cap for pHash & ELA
                        img.load()
                        # Keep working copy in memory so original handle stays read-only
                        working_copy = img.copy()

            # --- 1. Image Properties ---
            props_meta = {
                "format": fmt,
                "width": str(width),
                "height": str(height),
                "aspect_ratio": aspect_ratio,
                "color_mode": color_mode,
                "file_size_bytes": str(file_size_bytes),
                **encoding_info,
            }
            for k, v in props_meta.items():
                output.metadata_entries.append(
                    MetadataDraft(
                        source_tool="pillow",
                        group_name="image_properties",
                        key_name=k,
                        value_text=v,
                    )
                )

            output.findings.append(
                FindingDraft(
                    rule_id="IMG_PROPERTIES",
                    test_name="Image properties inspection",
                    status="pass",
                    category="structure",
                    severity="info",
                    confidence="high",
                    title_public="Image properties read successfully",
                    title_technical="Image dimensions, format, color mode, and encoding inspected",
                    observation_public=(
                        f"This is a {fmt} image measuring {width}×{height} pixels "
                        f"(color mode: {color_mode}, aspect ratio: {aspect_ratio})."
                    ),
                    observation_technical=(
                        f"Format={fmt}, Size={width}x{height}px, Mode={color_mode}, "
                        f"AspectRatio={aspect_ratio}, FileSize={file_size_bytes} bytes."
                    ),
                    explanation=(
                        "Basic image properties describe how the file is stored and decoded. "
                        "They provide context for all other checks."
                    ),
                    benign_explanation=(
                        "Cropping, resizing, taking screenshots, or saving in another format "
                        "all change dimensions, aspect ratio, or color mode innocently."
                    ),
                    limitations=(
                        "Dimensions and format alone cannot determine whether an image was edited "
                        "or whether any claim about it is true."
                    ),
                    technical_details=props_meta,
                )
            )

            # --- 2. EXIF Metadata Inspection ---
            for k, v in sorted(exif_dict.items()):
                output.metadata_entries.append(
                    MetadataDraft(
                        source_tool="pillow",
                        group_name="exif",
                        key_name=k,
                        value_text=v,
                    )
                )

            if exif_parse_note and not exif_dict:
                output.findings.append(
                    FindingDraft(
                        rule_id="IMG_EXIF_PARSE_ERROR",
                        test_name="EXIF metadata inspection",
                        status="inconclusive",
                        category="metadata",
                        severity="info",
                        confidence="low",
                        title_public="Image details could not be fully read",
                        title_technical="Malformed or unreadable EXIF metadata encountered",
                        observation_public="The image's embedded metadata section could not be parsed cleanly.",
                        observation_technical=exif_parse_note,
                        explanation=(
                            "EXIF metadata contains optional details like camera model or date. "
                            "Parsing errors are handled safely without altering the image."
                        ),
                        benign_explanation=(
                            "Some phones, older software, or social media pipelines write non-standard "
                            "metadata tags that parsers cannot decode."
                        ),
                        limitations="Missing or unreadable metadata cannot prove manipulation.",
                    )
                )
            elif not exif_dict:
                output.findings.append(
                    FindingDraft(
                        rule_id="IMG_EXIF_MISSING",
                        test_name="EXIF metadata inspection",
                        status="inconclusive",
                        category="metadata",
                        severity="info",
                        confidence="high",
                        title_public="No embedded camera metadata found",
                        title_technical="No EXIF tags present in image",
                        observation_public=(
                            "This image does not contain embedded EXIF metadata such as camera "
                            "make, model, capture date, or software tags."
                        ),
                        observation_technical=f"0 EXIF tags extracted via Pillow for {fmt} image.",
                        explanation=(
                            "Because EXIF metadata is absent, metadata-based checks could not be "
                            "performed. This is reported as informational only."
                        ),
                        benign_explanation=(
                            "Very common and normal: messaging apps (WhatsApp, Telegram), social "
                            "platforms, screenshots, and PNG exports routinely remove or omit EXIF tags "
                            "for privacy and smaller file sizes."
                        ),
                        limitations=(
                            "Missing metadata is NEVER proof that an image is fake or manipulated."
                        ),
                    )
                )
            else:
                key_summary = {k: exif_dict[k] for k in sorted(KEY_EXIF_FIELDS) if k in exif_dict}
                output.findings.append(
                    FindingDraft(
                        rule_id="IMG_EXIF_PRESENT",
                        test_name="EXIF metadata inspection",
                        status="pass",
                        category="metadata",
                        severity="info",
                        confidence="high",
                        title_public=f"Embedded image metadata found ({len(exif_dict)} tags)",
                        title_technical=f"Extracted {len(exif_dict)} EXIF tag(s) via Pillow",
                        observation_public=(
                            f"Found {len(exif_dict)} embedded metadata tag(s)."
                            + (f" Note: {exif_parse_note}" if exif_parse_note else "")
                        ),
                        observation_technical=(
                            f"Extracted {len(exif_dict)} tag(s). Key fields present: "
                            f"{', '.join(key_summary.keys()) or 'none of standard summary set'}."
                            + (f" Warning: {exif_parse_note}" if exif_parse_note else "")
                        ),
                        explanation=(
                            "EXIF metadata records optional details written by the camera, phone, "
                            "or app that saved the file. These tags can be helpful clues but are "
                            "easy to edit or strip."
                        ),
                        benign_explanation=(
                            "Photos edited for harmless reasons (cropping, rotating, brightness) "
                            "often retain camera tags while adding a Software tag."
                        ),
                        limitations=(
                            "EXIF tags are self-reported inside the file and can be modified or "
                            "copied from another file. Presence of EXIF does not prove authenticity."
                        ),
                        technical_details={
                            "tag_count": len(exif_dict),
                            "key_fields": key_summary,
                            **({"parse_note": exif_parse_note} if exif_parse_note else {}),
                        },
                    )
                )

                # Timestamp consistency check (only when both DateTimeOriginal & DateTime exist)
                dt_orig_raw = exif_dict.get("DateTimeOriginal")
                dt_mod_raw = exif_dict.get("DateTime")
                dt_orig = _parse_exif_datetime(dt_orig_raw)
                dt_mod = _parse_exif_datetime(dt_mod_raw)
                if dt_orig and dt_mod and dt_mod < dt_orig:
                    output.findings.append(
                        FindingDraft(
                            rule_id="IMG_EXIF_TIMESTAMP_ORDER",
                            test_name="EXIF timestamp consistency check",
                            status="warning",
                            category="metadata",
                            severity="low",
                            confidence="medium",
                            title_public="Image timestamps appear out of order",
                            title_technical="EXIF DateTime precedes DateTimeOriginal",
                            observation_public=(
                                f"The file's modified date ({dt_mod_raw}) is earlier than its "
                                f"original capture date ({dt_orig_raw})."
                            ),
                            observation_technical=(
                                f"DateTime ({dt_mod_raw}) < DateTimeOriginal ({dt_orig_raw})."
                            ),
                            explanation=(
                                "Normally a file's modified timestamp is the same as or later than "
                                "its capture timestamp."
                            ),
                            benign_explanation=(
                                "Incorrect device clocks, timezone conversions when copying between "
                                "devices, or third-party photo organizers can produce out-of-order dates "
                                "without any deception."
                            ),
                            limitations=(
                                "Timestamp differences alone cannot prove when or why an image changed."
                            ),
                            technical_details={
                                "DateTimeOriginal": dt_orig_raw,
                                "DateTime": dt_mod_raw,
                            },
                        )
                    )

            # --- 3. Perceptual Hash (pHash) ---
            phash_hex = compute_phash(working_copy)
            output.metadata_entries.append(
                MetadataDraft(
                    source_tool="opencv+pillow",
                    group_name="perceptual_hash",
                    key_name="phash_dct_64",
                    value_text=phash_hex,
                )
            )
            output.findings.append(
                FindingDraft(
                    rule_id="IMG_PHASH",
                    test_name="Perceptual hash (pHash) generation",
                    status="pass",
                    category="integrity",
                    severity="info",
                    confidence="high",
                    title_public="Visual similarity fingerprint (pHash) generated",
                    title_technical="64-bit DCT perceptual hash computed for visual comparison",
                    observation_public=f"Perceptual hash (pHash): {phash_hex}",
                    observation_technical=(
                        f"64-bit DCT pHash = {phash_hex}. Compare with other images using "
                        "bit-level Hamming distance (0..64)."
                    ),
                    explanation=(
                        "Unlike SHA-256 (which changes completely if even one byte changes), a "
                        "perceptual hash estimates visual similarity so resized or re-saved copies "
                        "can be compared later in Truth Trail."
                    ),
                    benign_explanation=(
                        "Two images with similar pHashes may simply be harmless resized thumbnails, "
                        "screenshots, or very similar scenes."
                    ),
                    limitations=(
                        "pHash is NOT a cryptographic fingerprint and does NOT detect subtle local "
                        "edits, text swaps, or fake claims. Always use SHA-256 for exact file integrity."
                    ),
                    technical_details={"phash_dct_64": phash_hex, "algorithm": "32x32 DCT 8x8 median"},
                )
            )

            # --- 4. Error Level Analysis (ELA) — JPEG only ---
            if fmt == "JPEG":
                ela_artifact, ela_details = _generate_ela_artifact(working_copy, artifacts_dir)
                artifact_idx = len(output.artifacts)
                output.artifacts.append(ela_artifact)

                output.findings.append(
                    FindingDraft(
                        rule_id="IMG_ELA_JPEG",
                        test_name="Error Level Analysis (ELA)",
                        status="inconclusive",
                        category="visual_anomaly",
                        severity="info",
                        confidence="low",
                        title_public="Visual compression preview (ELA) generated for review",
                        title_technical="Derived JPEG Error Level Analysis artifact generated",
                        observation_public=(
                            "An Error Level Analysis (ELA) image was saved separately as a derived "
                            "preview to help reviewers inspect compression differences across the JPEG."
                        ),
                        observation_technical=(
                            f"Re-saved at JPEG quality {ela_details['ela_quality']} and scaled "
                            f"{ela_details['scale_factor']}x (max diff={ela_details['max_channel_diff']}, "
                            f"mean diff={ela_details['mean_channel_diff']})."
                        ),
                        explanation=(
                            "ELA re-saves a JPEG at a known quality and highlights pixel differences. "
                            "It is strictly an investigative visualization, never a pass/fail verdict."
                        ),
                        benign_explanation=(
                            "Bright edges, sharp text, high-contrast objects, sky gradients, resizing, "
                            "and normal re-saving routinely create bright or uneven ELA patterns in "
                            "completely unedited photos."
                        ),
                        limitations=(
                            "ELA can produce misleading patterns and CANNOT independently establish "
                            "manipulation. Multiple JPEG saves flatten ELA differences across the image."
                        ),
                        artifact_ref_index=artifact_idx,
                        technical_details=ela_details,
                    )
                )
            else:
                output.findings.append(
                    FindingDraft(
                        rule_id="IMG_ELA_UNSUPPORTED",
                        test_name="Error Level Analysis (ELA)",
                        status="inconclusive",
                        category="visual_anomaly",
                        severity="info",
                        confidence="high",
                        title_public=f"Compression preview (ELA) skipped for {fmt} image",
                        title_technical=f"ELA not applicable to {fmt} format (JPEG only)",
                        observation_public=(
                            f"ELA was not run because this file is {fmt}, not JPEG."
                        ),
                        observation_technical=(
                            f"Skipped ELA because format '{fmt}' does not use the JPEG lossy block "
                            "compression model that ELA depends on."
                        ),
                        explanation=(
                            "Running ELA on lossless PNG or other non-JPEG formats produces "
                            "misleading images that are not forensically meaningful."
                        ),
                        benign_explanation="Many genuine screenshots and camera exports are saved as PNG, WebP, or TIFF.",
                        limitations="Use other visual, metadata, and external corroboration checks for non-JPEG images.",
                        technical_details={"skipped_for_format": fmt},
                    )
                )

            return output

        except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
            output.status = "failed"
            output.error_message = "Image exceeded safe decoded pixel limits."
            output.findings.append(
                FindingDraft(
                    rule_id="IMG_DECOMPRESSION_BOMB",
                    test_name="Image pixel limit check",
                    status="error",
                    category="structure",
                    severity="info",
                    confidence="high",
                    title_public="Image blocked by safety size limit",
                    title_technical="Pillow raised decompression bomb protection error",
                    observation_public="The image could not be decoded safely within local memory limits.",
                    observation_technical=str(exc),
                    explanation="This protects your laptop from excessively large decoded images.",
                    benign_explanation="Rarely triggered by extremely high-resolution scans.",
                    limitations="Analysis could not run.",
                )
            )
            return output
        except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
            output.status = "failed"
            output.error_message = "The stored image could not be parsed cleanly."
            output.findings.append(
                FindingDraft(
                    rule_id="IMG_PARSE_ERROR",
                    test_name="Image decode check",
                    status="error",
                    category="structure",
                    severity="info",
                    confidence="high",
                    title_public="Image could not be analyzed",
                    title_technical="Malformed or corrupted image encountered during analysis",
                    observation_public="The image data could not be decoded cleanly for analysis.",
                    observation_technical=f"{type(exc).__name__}: {exc}",
                    explanation="Truncated or corrupted files stop analysis safely without crashing the app.",
                    benign_explanation="Incomplete downloads or storage errors can corrupt image files.",
                    limitations="No forensic image checks could be completed.",
                )
            )
            return output
        finally:
            Image.MAX_IMAGE_PIXELS = previous_limit
