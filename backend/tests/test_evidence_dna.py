"""Tests for Milestone 2: Evidence DNA (upload, validation, vault, SHA-256, custody history)."""

from __future__ import annotations

import hashlib
import io
import os
import sqlite3
import stat
from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.config import ResourceLimits, Settings
from app.db.init_db import init_database
from app.main import app


def _make_png_bytes(color: tuple[int, int, int] = (20, 120, 220)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (32, 24), color=color).save(buf, format="PNG")
    return buf.getvalue()


def _make_jpeg_bytes(color: tuple[int, int, int] = (220, 80, 40)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (32, 24), color=color).save(buf, format="JPEG")
    return buf.getvalue()


def _make_pdf_bytes(text: str = "PROOF OF REALITY Milestone 2 test PDF") -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


@pytest.fixture()
def isolated_settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Settings:
    """Use an isolated temporary storage directory so tests never touch user data."""
    storage_dir = tmp_path / "storage"
    test_settings = Settings(
        app_name="PROOF OF REALITY TEST",
        app_version="0.1.0",
        environment="test",
        api_host="127.0.0.1",
        api_port=8000,
        cors_origins=("http://127.0.0.1:5173",),
        storage_dir=storage_dir,
        sqlite_filename="test_por.db",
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
    monkeypatch.setattr("app.api.health.settings", test_settings)
    return test_settings


def _assert_no_local_paths_exposed(payload_text: str, storage_dir: Path) -> None:
    assert "vault_path" not in payload_text
    assert str(storage_dir) not in payload_text
    assert str(storage_dir).replace("\\", "/") not in payload_text


def test_valid_image_upload_and_sha256_and_download(isolated_settings: Settings) -> None:
    raw = _make_png_bytes()
    expected_sha = hashlib.sha256(raw).hexdigest()

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/evidence",
            files={"file": ("sample_photo.png", raw, "application/octet-stream")},
            data={"mode": "public", "notes": "Test PNG intake"},
        )
        assert response.status_code == 201
        body = response.json()
        _assert_no_local_paths_exposed(response.text, isolated_settings.storage_dir)

        assert body["upload_status"] == "registered"
        assert body["original_filename"] == "sample_photo.png"
        assert body["detected_mime"] == "image/png"
        assert body["evidence_type"] == "image"
        assert body["file_size_bytes"] == len(raw)
        assert body["sha256"] == expected_sha
        assert body["authenticity_label"] == "not_analyzed"

        evidence_id = body["id"]
        # Confirm vault file uses server-generated UUID name, never user filename
        vault_files = list(isolated_settings.vault_dir.iterdir())
        assert len(vault_files) == 1
        assert vault_files[0].name == f"{evidence_id}.png"

        # Original bytes preserved on download
        dl = client.get(f"/api/v1/evidence/{evidence_id}/download")
        assert dl.status_code == 200
        assert dl.content == raw
        assert dl.headers.get("x-content-type-options") == "nosniff"


def test_valid_pdf_upload_and_sha256_correctness(isolated_settings: Settings) -> None:
    raw = _make_pdf_bytes("Real PDF bytes for SHA-256 verification")
    expected_sha = hashlib.sha256(raw).hexdigest()

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/evidence",
            files={"file": ("statement.pdf", raw, "text/plain")},  # intentionally wrong browser MIME
            data={"mode": "professional", "notes": "Submitted PDF copy"},
        )
        assert response.status_code == 201
        body = response.json()
        _assert_no_local_paths_exposed(response.text, isolated_settings.storage_dir)

        assert body["detected_mime"] == "application/pdf"
        assert body["evidence_type"] == "pdf"
        assert body["sha256"] == expected_sha
        assert body["file_size_bytes"] == len(raw)
        assert body["mode"] == "professional"


def test_path_traversal_filename_is_sanitized_and_isolated(isolated_settings: Settings) -> None:
    raw = _make_jpeg_bytes()
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/evidence",
            files={"file": ("../../windows/system32/..\\evil.jpg", raw, "image/jpeg")},
            data={"mode": "professional"},
        )
        assert response.status_code == 201
        body = response.json()
        assert body["original_filename"] == "evil.jpg"
        assert ".." not in body["original_filename"]
        vault_files = list(isolated_settings.vault_dir.iterdir())
        assert len(vault_files) == 1
        assert vault_files[0].name == f"{body['id']}.jpg"


def test_oversized_upload_rejection(isolated_settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    small_settings = Settings(
        **{
            **isolated_settings.__dict__,
            "limits": ResourceLimits(
                **{
                    **isolated_settings.limits.__dict__,
                    "max_image_bytes": 100,
                    "max_pdf_bytes": 200,
                }
            ),
        }
    )
    monkeypatch.setattr("app.api.evidence.settings", small_settings)

    oversized_png = _make_png_bytes()
    assert len(oversized_png) > 100

    oversized_pdf = _make_pdf_bytes("A" * 500)
    assert len(oversized_pdf) > 200

    with TestClient(app) as client:
        img_resp = client.post(
            "/api/v1/evidence",
            files={"file": ("huge.png", oversized_png, "image/png")},
        )
        assert img_resp.status_code == 413
        assert img_resp.json()["error"]["code"] == "FILE_TOO_LARGE"

        pdf_resp = client.post(
            "/api/v1/evidence",
            files={"file": ("huge.pdf", oversized_pdf, "application/pdf")},
        )
        assert pdf_resp.status_code == 413
        assert pdf_resp.json()["error"]["code"] == "FILE_TOO_LARGE"

    # No orphan or staging files should remain in vault
    assert list(isolated_settings.vault_dir.iterdir()) == []


def test_invalid_and_spoofed_files_rejected(isolated_settings: Settings) -> None:
    valid_pdf = _make_pdf_bytes()
    valid_png = _make_png_bytes()

    with TestClient(app) as client:
        # 1. Unsupported extension
        r1 = client.post("/api/v1/evidence", files={"file": ("malware.exe", b"MZ1234", "image/jpeg")})
        assert r1.status_code == 415
        assert r1.json()["error"]["code"] == "UNSUPPORTED_FILE_TYPE"

        # 2. Fake JPG with forged MIME type
        r2 = client.post("/api/v1/evidence", files={"file": ("fake.jpg", b"not an image at all", "image/jpeg")})
        assert r2.status_code == 415
        assert r2.json()["error"]["code"] == "UNSUPPORTED_FILE_TYPE"

        # 3. Cross-family spoof: valid PDF renamed .jpg
        r3 = client.post("/api/v1/evidence", files={"file": ("sneaky.jpg", valid_pdf, "image/jpeg")})
        assert r3.status_code == 415
        assert r3.json()["error"]["code"] == "TYPE_MISMATCH"

        # 4. Cross-family spoof: valid PNG renamed .pdf
        r4 = client.post("/api/v1/evidence", files={"file": ("sneaky.pdf", valid_png, "application/pdf")})
        assert r4.status_code == 415
        assert r4.json()["error"]["code"] == "TYPE_MISMATCH"

        # 5. Malformed JPEG header with garbage body
        r5 = client.post("/api/v1/evidence", files={"file": ("broken.jpg", b"\xff\xd8\xff\xe0garbage", "image/jpeg")})
        assert r5.status_code == 415
        assert r5.json()["error"]["code"] == "MALFORMED_FILE"

        # 6. Malformed PDF header with garbage body
        r6 = client.post("/api/v1/evidence", files={"file": ("broken.pdf", b"%PDF-1.4\nnot a real pdf", "application/pdf")})
        assert r6.status_code == 415
        assert r6.json()["error"]["code"] == "MALFORMED_FILE"

        # 7. Empty file
        r7 = client.post("/api/v1/evidence", files={"file": ("empty.png", b"", "image/png")})
        assert r7.status_code == 400
        assert r7.json()["error"]["code"] == "EMPTY_FILE"

    assert list(isolated_settings.vault_dir.iterdir()) == []


def test_duplicate_detection_history_and_chain_tamper_detection(isolated_settings: Settings) -> None:
    raw = _make_png_bytes((10, 200, 150))

    with TestClient(app) as client:
        first = client.post("/api/v1/evidence", files={"file": ("copy1.png", raw, "image/png")})
        second = client.post("/api/v1/evidence", files={"file": ("copy2.png", raw, "image/png")})
        assert first.status_code == 201
        assert second.status_code == 201

        first_id = first.json()["id"]
        assert first_id in second.json()["matching_evidence_ids"]

        # Add manual custody note
        note_resp = client.post(
            f"/api/v1/evidence/{first_id}/dna/events",
            json={"summary": "Confirmed receipt from requester.", "details": {"channel": "local"}},
        )
        assert note_resp.status_code == 201
        assert note_resp.json()["event_type"] == "ANALYST_NOTE"

        # History endpoint confirms valid tamper-evident chain
        hist = client.get(f"/api/v1/evidence/{first_id}/dna/events")
        assert hist.status_code == 200
        hist_body = hist.json()
        assert hist_body["chain_valid"] is True
        assert "tamper-evident" in hist_body["limitation_note"].lower()
        assert "not tamper-proof" in hist_body["limitation_note"].lower()
        assert [e["event_type"] for e in hist_body["items"]] == ["INGESTED", "ANALYST_NOTE"]

        # Simulate silent SQLite edit -> chain_valid must become False
        conn = sqlite3.connect(str(isolated_settings.db_path))
        try:
            conn.execute(
                "UPDATE evidence_events SET summary = 'Altered text' WHERE evidence_id = ? AND event_type = 'INGESTED';",
                (first_id,),
            )
            conn.commit()
        finally:
            conn.close()

        hist_after = client.get(f"/api/v1/evidence/{first_id}/dna/events")
        assert hist_after.status_code == 200
        assert hist_after.json()["chain_valid"] is False


def test_integrity_verification_match_and_mismatch(isolated_settings: Settings) -> None:
    raw = _make_png_bytes((200, 100, 50))

    with TestClient(app) as client:
        upload = client.post("/api/v1/evidence", files={"file": ("verify_me.png", raw, "image/png")})
        assert upload.status_code == 201
        evidence_id = upload.json()["id"]

        # 1. Verify untouched stored bytes
        v1 = client.post(f"/api/v1/evidence/{evidence_id}/verify-integrity")
        assert v1.status_code == 200
        v1_body = v1.json()
        assert v1_body["matches"] is True
        assert v1_body["integrity_status"] == "verified_match"
        assert v1_body["dna_chain_valid"] is True

        # 2. Tamper stored vault file on disk (simulating admin/external alteration)
        vault_file = isolated_settings.vault_dir / f"{evidence_id}.png"
        os.chmod(vault_file, stat.S_IWRITE | stat.S_IREAD)
        vault_file.write_bytes(raw + b"tampered")

        v2 = client.post(f"/api/v1/evidence/{evidence_id}/verify-integrity")
        assert v2.status_code == 200
        v2_body = v2.json()
        assert v2_body["matches"] is False
        assert v2_body["integrity_status"] == "mismatch_detected"
        assert v2_body["current_sha256"] != v2_body["recorded_sha256"]

        # 3. Verify missing vault file flags mismatch cleanly
        vault_file.unlink()
        v3 = client.post(f"/api/v1/evidence/{evidence_id}/verify-integrity")
        assert v3.status_code == 200
        v3_body = v3.json()
        assert v3_body["matches"] is False
        assert v3_body["integrity_status"] == "mismatch_detected"
        assert v3_body["current_sha256"] is None

        # Custody history recorded every verification step
        hist = client.get(f"/api/v1/evidence/{evidence_id}/dna/events")
        assert [e["event_type"] for e in hist.json()["items"]] == [
            "INGESTED",
            "INTEGRITY_VERIFIED",
            "INTEGRITY_MISMATCH",
            "INTEGRITY_MISMATCH",
        ]


def test_database_persistence_and_three_pillars(isolated_settings: Settings) -> None:
    raw = _make_pdf_bytes("Persistence test document")

    # Session 1: upload
    with TestClient(app) as client1:
        up = client1.post("/api/v1/evidence", files={"file": ("persist.pdf", raw, "application/pdf")})
        assert up.status_code == 201
        evidence_id = up.json()["id"]

    # Session 2: fresh TestClient confirms SQLite persistence
    with TestClient(app) as client2:
        listed = client2.get("/api/v1/evidence")
        assert listed.status_code == 200
        assert listed.json()["total"] == 1
        assert listed.json()["items"][0]["id"] == evidence_id

        detail = client2.get(f"/api/v1/evidence/{evidence_id}")
        assert detail.status_code == 200
        body = detail.json()
        _assert_no_local_paths_exposed(detail.text, isolated_settings.storage_dir)

        assert set(body["pillars"].keys()) == {"integrity", "authenticity_signals", "truthfulness"}
        assert body["pillars"]["authenticity_signals"]["label"] == "not_analyzed"
        assert body["pillars"]["truthfulness"]["status"] == "not_determinable_by_file_analysis"
        assert "is_fake" not in body
        assert "fake_percentage" not in body
