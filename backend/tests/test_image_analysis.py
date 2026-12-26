"""Tests for Milestone 3: Reality Check — Image Forensics."""

from __future__ import annotations

import hashlib
import io
import os
import stat
from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from app.analyzers.image_analyzer import ImageAnalyzer
from app.analyzers.phash import compute_phash, hamming_distance
from app.config import ResourceLimits, Settings
from app.db.init_db import init_database
from app.main import app


def _make_textured_image(width: int = 120, height: int = 80, variant: str = "gradient") -> Image.Image:
    img = Image.new("RGB", (width, height), color=(240, 240, 240))
    draw = ImageDraw.Draw(img)
    if variant == "gradient":
        for x in range(width):
            draw.line([(x, 0), (x, height)], fill=(x * 2 % 255, 90, 180))
        draw.rectangle([20, 15, 70, 55], fill=(220, 40, 40))
    else:
        for y in range(0, height, 8):
            draw.rectangle([0, y, width, y + 3], fill=(20, 30, 160))
        draw.ellipse([30, 10, 90, 70], fill=(240, 200, 20))
    return img


def _make_jpeg_bytes(
    *,
    with_exif: bool = False,
    out_of_order_dates: bool = False,
    variant: str = "gradient",
) -> bytes:
    img = _make_textured_image(variant=variant)
    buf = io.BytesIO()
    if with_exif:
        exif = Image.Exif()
        exif[271] = "TestCamCorp"       # Make
        exif[272] = "Model-X100"        # Model
        exif[274] = 1                   # Orientation
        exif[305] = "UnitTestEditor 1.0"  # Software
        if out_of_order_dates:
            exif[306] = "2024:01:01 10:00:00"    # DateTime (modified)
            exif[36867] = "2025:06:15 12:30:00"  # DateTimeOriginal
        else:
            exif[306] = "2025:06:15 12:35:00"    # DateTime
            exif[36867] = "2025:06:15 12:30:00"  # DateTimeOriginal
        img.save(buf, format="JPEG", quality=92, exif=exif.tobytes())
    else:
        img.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def _make_png_bytes() -> bytes:
    img = _make_textured_image(100, 50)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _make_pdf_bytes() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Sample PDF for Milestone 3 rejection test")
    raw = doc.tobytes()
    doc.close()
    return raw


@pytest.fixture()
def isolated_settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Settings:
    storage_dir = tmp_path / "storage"
    test_settings = Settings(
        app_name="PROOF OF REALITY TEST",
        app_version="0.1.0",
        environment="test",
        api_host="127.0.0.1",
        api_port=8000,
        cors_origins=("http://127.0.0.1:5173",),
        storage_dir=storage_dir,
        sqlite_filename="test_m3.db",
        exiftool_path=None,
        limits=ResourceLimits(
            max_image_bytes=25 * 1024 * 1024,
            max_image_pixels=40_000_000,
            max_pdf_bytes=50 * 1024 * 1024,
            max_pdf_pages_processed=200,
            max_pdf_thumbnail_pages=10,
            max_pdf_render_dpi=144,
            pdf_processing_timeout_seconds=30,
            exiftool_timeout_seconds=20,
        ),
    )
    test_settings.ensure_storage_dirs()
    init_database(test_settings.db_path)

    monkeypatch.setattr("app.main.settings", test_settings)
    monkeypatch.setattr("app.api.evidence.settings", test_settings)
    monkeypatch.setattr("app.api.analysis.settings", test_settings)
    monkeypatch.setattr("app.api.health.settings", test_settings)
    return test_settings


def _upload_file(client: TestClient, filename: str, raw: bytes, mime: str) -> str:
    resp = client.post(
        "/api/v1/evidence",
        files={"file": (filename, raw, mime)},
        data={"mode": "professional"},
    )
    assert resp.status_code == 201
    return str(resp.json()["id"])


def test_jpeg_metadata_extraction_ela_phash_and_sha256_preserved(isolated_settings: Settings) -> None:
    raw = _make_jpeg_bytes(with_exif=True)
    expected_sha = hashlib.sha256(raw).hexdigest()

    with TestClient(app) as client:
        evidence_id = _upload_file(client, "camera_sample.jpg", raw, "image/jpeg")

        analyze_resp = client.post(f"/api/v1/evidence/{evidence_id}/analyze?mode=professional")
        assert analyze_resp.status_code == 200
        assert str(isolated_settings.storage_dir) not in analyze_resp.text

        body = analyze_resp.json()
        assert body["evidence_id"] == evidence_id
        assert body["integrity_status"] == "verified_match"
        assert body["authenticity_label"] == "informational_notes_only"

        # Image properties
        props = body["image_properties"]
        assert props["format"] == "JPEG"
        assert props["width"] == "120"
        assert props["height"] == "80"
        assert props["color_mode"] == "RGB"
        assert props["aspect_ratio"].startswith("3:2")

        # EXIF metadata extracted
        exif = body["exif_metadata"]
        assert exif["Make"] == "TestCamCorp"
        assert exif["Model"] == "Model-X100"
        assert exif["Software"] == "UnitTestEditor 1.0"

        # pHash generated
        assert body["phash"] is not None
        assert len(body["phash"]) == 16
        assert "sha-256" in body["phash_note"].lower()

        # ELA artifact created separately in storage/artifacts/ and servable
        assert len(body["artifacts"]) == 1
        art = body["artifacts"][0]
        assert art["artifact_type"] == "ela_heatmap"
        assert art["is_derived"] is True

        art_resp = client.get(art["url"])
        assert art_resp.status_code == 200
        assert art_resp.headers["content-type"] == "image/png"
        assert art_resp.headers.get("x-content-type-options") == "nosniff"
        assert art_resp.headers.get("x-artifact-type") == "derived-visualization"

        # Findings contain all required fields
        rules = {f["rule_id"]: f for f in body["findings"]}
        assert "IMG_PROPERTIES" in rules
        assert "IMG_EXIF_PRESENT" in rules
        assert "IMG_PHASH" in rules
        assert "IMG_ELA_JPEG" in rules
        for finding in body["findings"]:
            assert finding["finding_code"].startswith("F-")
            assert finding["test_name"]
            assert finding["status"] in {"pass", "warning", "inconclusive", "error"}
            assert finding["observation"]
            assert finding["explanation"]
            assert finding["benign_explanation"]
            assert finding["limitations"]

        # Original SHA-256 is completely unchanged after analysis
        verify_resp = client.post(f"/api/v1/evidence/{evidence_id}/verify-integrity")
        assert verify_resp.status_code == 200
        assert verify_resp.json()["matches"] is True
        assert verify_resp.json()["current_sha256"] == expected_sha


def test_missing_exif_is_informational_never_fake(isolated_settings: Settings) -> None:
    raw = _make_jpeg_bytes(with_exif=False)

    with TestClient(app) as client:
        evidence_id = _upload_file(client, "stripped_chat.jpg", raw, "image/jpeg")
        resp = client.post(f"/api/v1/evidence/{evidence_id}/analyze?mode=public")
        assert resp.status_code == 200
        body = resp.json()

        assert body["exif_metadata"] == {}
        assert body["authenticity_label"] == "informational_notes_only"
        # Public mode hides raw metadata_entries table
        assert body["metadata_entries"] == []

        rules = {f["rule_id"]: f for f in body["findings"]}
        missing_exif = rules["IMG_EXIF_MISSING"]
        assert missing_exif["status"] == "inconclusive"
        assert "never proof" in missing_exif["limitations"].lower()
        assert "messaging" in missing_exif["benign_explanation"].lower()


def test_out_of_order_exif_dates_produces_warning_with_benign_note(isolated_settings: Settings) -> None:
    raw = _make_jpeg_bytes(with_exif=True, out_of_order_dates=True)

    with TestClient(app) as client:
        evidence_id = _upload_file(client, "clock_skew.jpg", raw, "image/jpeg")
        resp = client.post(f"/api/v1/evidence/{evidence_id}/analyze?mode=professional")
        assert resp.status_code == 200
        body = resp.json()

        assert body["authenticity_label"] == "review_recommended"
        rules = {f["rule_id"]: f for f in body["findings"]}
        ts_finding = rules["IMG_EXIF_TIMESTAMP_ORDER"]
        assert ts_finding["status"] == "warning"
        assert "clock" in ts_finding["benign_explanation"].lower()


def test_png_inspection_skips_ela_cleanly(isolated_settings: Settings) -> None:
    raw = _make_png_bytes()

    with TestClient(app) as client:
        evidence_id = _upload_file(client, "screenshot.png", raw, "image/png")
        resp = client.post(f"/api/v1/evidence/{evidence_id}/analyze?mode=professional")
        assert resp.status_code == 200
        body = resp.json()

        assert body["image_properties"]["format"] == "PNG"
        assert body["image_properties"]["width"] == "100"
        assert body["image_properties"]["height"] == "50"
        assert body["artifacts"] == []
        assert list(isolated_settings.artifacts_dir.iterdir()) == []

        rules = {f["rule_id"]: f for f in body["findings"]}
        assert rules["IMG_ELA_UNSUPPORTED"]["status"] == "inconclusive"
        assert "skipped ela" in rules["IMG_ELA_UNSUPPORTED"]["observation"].lower()


def test_phash_generation_and_hamming_distance_comparison() -> None:
    img_original = _make_textured_image(120, 80, variant="gradient")
    img_resized = img_original.resize((60, 40), Image.Resampling.LANCZOS)
    img_different = _make_textured_image(120, 80, variant="stripes")

    h_orig = compute_phash(img_original)
    h_resized = compute_phash(img_resized)
    h_diff = compute_phash(img_different)

    assert len(h_orig) == 16
    assert hamming_distance(h_orig, h_orig) == 0
    dist_resized = hamming_distance(h_orig, h_resized)
    dist_diff = hamming_distance(h_orig, h_diff)
    assert dist_resized < dist_diff

    with pytest.raises(ValueError):
        hamming_distance("short", h_orig)


def test_malformed_image_handled_safely_by_analyzer(tmp_path: Path) -> None:
    corrupt_file = tmp_path / "corrupt.jpg"
    corrupt_file.write_bytes(b"\xff\xd8\xff\xe0not_valid_jpeg_body")

    output = ImageAnalyzer().analyze(
        file_path=corrupt_file,
        artifacts_dir=tmp_path / "artifacts",
        max_image_pixels=40_000_000,
    )
    assert output.status == "failed"
    assert output.findings[0].status == "error"
    assert output.findings[0].rule_id == "IMG_PARSE_ERROR"


def test_unsupported_evidence_and_missing_resources_rejected(isolated_settings: Settings) -> None:
    import sqlite3

    # Insert a 'video' evidence item directly to verify /analyze rejects unsupported types cleanly
    video_id = "video-test-0000-0000-000000000001"
    conn = sqlite3.connect(str(isolated_settings.db_path))
    try:
        conn.execute(
            """
            INSERT INTO evidence_items (
                id, case_id, mode, original_filename, declared_extension,
                detected_mime, evidence_type, file_size_bytes, sha256,
                vault_path, notes, integrity_status, authenticity_label,
                last_verified_at, ingested_at
            ) VALUES (?, NULL, 'professional', 'clip.mp4', '.mp4', 'video/mp4', 'video',
                      1234, 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa',
                      'clip.mp4', '', 'matched_at_ingest', 'not_analyzed', NULL, '2026-12-26T00:00:00Z');
            """,
            (video_id,),
        )
        conn.commit()
    finally:
        conn.close()

    with TestClient(app) as client:
        # Unsupported evidence type ('video') rejected by /analyze
        r_video = client.post(f"/api/v1/evidence/{video_id}/analyze")
        assert r_video.status_code == 415
        assert r_video.json()["error"]["code"] == "UNSUPPORTED_EVIDENCE_TYPE"

        # Missing evidence ID
        r_missing = client.post("/api/v1/evidence/nonexistent-id/analyze")
        assert r_missing.status_code == 404
        assert r_missing.json()["error"]["code"] == "EVIDENCE_NOT_FOUND"

        # Missing artifact ID
        r_art = client.get("/api/v1/artifacts/nonexistent-artifact")
        assert r_art.status_code == 404
        assert r_art.json()["error"]["code"] == "ARTIFACT_NOT_FOUND"


def test_integrity_mismatch_blocks_analysis(isolated_settings: Settings) -> None:
    raw = _make_jpeg_bytes(with_exif=False)

    with TestClient(app) as client:
        evidence_id = _upload_file(client, "tamper_before_analyze.jpg", raw, "image/jpeg")

        # Tamper vault file on disk before analysis
        vault_file = isolated_settings.vault_dir / f"{evidence_id}.jpg"
        os.chmod(vault_file, stat.S_IWRITE | stat.S_IREAD)
        vault_file.write_bytes(raw + b"corrupted")

        resp = client.post(f"/api/v1/evidence/{evidence_id}/analyze")
        assert resp.status_code == 409
        assert resp.json()["error"]["code"] == "INTEGRITY_MISMATCH"


def test_analysis_persistence_and_custody_history_integration(isolated_settings: Settings) -> None:
    raw = _make_jpeg_bytes(with_exif=True)

    # Session 1: upload and analyze
    with TestClient(app) as client1:
        evidence_id = _upload_file(client1, "persist_check.jpg", raw, "image/jpeg")
        before_get = client1.get(f"/api/v1/evidence/{evidence_id}/analysis")
        assert before_get.status_code == 404
        assert before_get.json()["error"]["code"] == "ANALYSIS_NOT_FOUND"

        run_resp = client1.post(f"/api/v1/evidence/{evidence_id}/analyze?mode=public")
        assert run_resp.status_code == 200

    # Session 2: fresh TestClient reads persisted analysis & custody history
    with TestClient(app) as client2:
        pro_resp = client2.get(f"/api/v1/evidence/{evidence_id}/analysis?mode=professional")
        assert pro_resp.status_code == 200
        assert pro_resp.json()["mode"] == "professional"
        assert len(pro_resp.json()["metadata_entries"]) > 0

        pub_resp = client2.get(f"/api/v1/evidence/{evidence_id}/analysis?mode=public")
        assert pub_resp.status_code == 200
        assert pub_resp.json()["mode"] == "public"
        assert pub_resp.json()["metadata_entries"] == []

        hist = client2.get(f"/api/v1/evidence/{evidence_id}/dna/events")
        assert hist.status_code == 200
        assert hist.json()["chain_valid"] is True
        event_types = [e["event_type"] for e in hist.json()["items"]]
        assert event_types == ["INGESTED", "INTEGRITY_VERIFIED", "ANALYZED"]

        detail = client2.get(f"/api/v1/evidence/{evidence_id}")
        assert detail.status_code == 200
        assert detail.json()["pillars"]["authenticity_signals"]["label"] == "informational_notes_only"
