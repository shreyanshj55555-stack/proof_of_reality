"""Tests for Milestone 4: Reality Check — PDF Forensics."""

from __future__ import annotations

import hashlib
import io
import os
import stat
from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.analyzers.pdf_analyzer import PdfAnalyzer
from app.config import ResourceLimits, Settings
from app.db.init_db import init_database
from app.main import app


def _make_clean_pdf(
    *,
    pages: int = 1,
    author: str = "Test Author",
    title: str = "Test Document",
    creator: str = "Test Creator",
    producer: str = "Test Producer",
    creation_date: str = "D:20261224100000Z",
    mod_date: str = "D:20261224100500Z",
    with_embedded_image: bool = False,
) -> bytes:
    doc = pymupdf.open()
    for i in range(pages):
        page = doc.new_page(width=612, height=792)
        page.insert_text((72, 72), f"PROOF OF REALITY synthetic PDF page {i + 1}")
        if with_embedded_image and i == 0:
            buf = io.BytesIO()
            Image.new("RGB", (40, 30), color=(30, 140, 200)).save(buf, format="PNG")
            page.insert_image(pymupdf.Rect(72, 120, 152, 180), stream=buf.getvalue())
    doc.set_metadata(
        {
            "author": author,
            "title": title,
            "creator": creator,
            "producer": producer,
            "creationDate": creation_date,
            "modDate": mod_date,
        }
    )
    raw = doc.tobytes()
    doc.close()
    return raw


def _make_encrypted_pdf(password: str = "secret123") -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Confidential encrypted content")
    raw = doc.tobytes(
        encryption=pymupdf.PDF_ENCRYPT_AES_256,
        user_pw=password,
        owner_pw=password,
    )
    doc.close()
    return raw


def _make_pdf_with_attachment_and_js() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "PDF with attachment and JavaScript action")
    doc.embfile_add("invoice_data.txt", b"sample embedded attachment", filename="invoice_data.txt")
    # Add a JavaScript object into catalog/xref safely without executing anything
    js_xref = doc.get_new_xref()
    doc.update_object(js_xref, "<< /S /JavaScript /JS (app.alert('test');) >>")
    cat_xref = doc.pdf_catalog()
    doc.xref_set_key(cat_xref, "OpenAction", f"{js_xref} 0 R")
    raw = doc.tobytes()
    doc.close()
    return raw


def _make_pdf_with_signature_field() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Signed document placeholder")
    widget = pymupdf.Widget()
    widget.field_type = pymupdf.PDF_WIDGET_TYPE_SIGNATURE
    widget.field_name = "Signature1"
    widget.rect = pymupdf.Rect(72, 140, 250, 190)
    page.add_widget(widget)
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
        sqlite_filename="test_m4.db",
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


def _upload_pdf(client: TestClient, filename: str, raw: bytes) -> str:
    resp = client.post(
        "/api/v1/evidence",
        files={"file": (filename, raw, "application/pdf")},
        data={"mode": "professional"},
    )
    assert resp.status_code == 201
    return str(resp.json()["id"])


def test_clean_pdf_metadata_structure_previews_and_sha256_preserved(isolated_settings: Settings) -> None:
    raw = _make_clean_pdf(pages=2, with_embedded_image=True)
    expected_sha = hashlib.sha256(raw).hexdigest()

    with TestClient(app) as client:
        evidence_id = _upload_pdf(client, "report.pdf", raw)
        resp = client.post(f"/api/v1/evidence/{evidence_id}/analyze?mode=professional")
        assert resp.status_code == 200
        assert str(isolated_settings.storage_dir) not in resp.text

        body = resp.json()
        assert body["evidence_type"] == "pdf"
        assert body["integrity_status"] == "verified_match"
        assert body["authenticity_label"] == "informational_notes_only"

        # Metadata
        meta = body["pdf_metadata"]
        assert meta["author"] == "Test Author"
        assert meta["title"] == "Test Document"
        assert meta["creator"] == "Test Creator"
        assert meta["producer"] == "Test Producer"

        # Structure
        struct = body["pdf_structure"]
        assert struct["page_count"] == "2"
        assert struct["embedded_image_objects"] == "1"
        assert int(struct["total_text_chars"]) > 0
        assert int(struct["font_count"]) >= 1

        # Page preview PNGs created & servable
        assert len(body["artifacts"]) == 2
        assert [a["page_number"] for a in body["artifacts"]] == [1, 2]
        art_resp = client.get(body["artifacts"][0]["url"])
        assert art_resp.status_code == 200
        assert art_resp.headers["content-type"] == "image/png"
        assert art_resp.headers.get("x-content-type-options") == "nosniff"

        # Original SHA-256 preserved
        verify_resp = client.post(f"/api/v1/evidence/{evidence_id}/verify-integrity")
        assert verify_resp.status_code == 200
        assert verify_resp.json()["current_sha256"] == expected_sha


def test_pdf_thumbnail_cap_enforced_at_10_pages(isolated_settings: Settings) -> None:
    raw = _make_clean_pdf(pages=12)

    with TestClient(app) as client:
        evidence_id = _upload_pdf(client, "twelve_pages.pdf", raw)
        resp = client.post(f"/api/v1/evidence/{evidence_id}/analyze?mode=professional")
        assert resp.status_code == 200
        body = resp.json()

        assert body["pdf_structure"]["page_count"] == "12"
        assert len(body["artifacts"]) == 10
        assert [a["page_number"] for a in body["artifacts"]] == list(range(1, 11))


def test_incremental_updates_and_out_of_order_dates_flagged_with_benign_notes(isolated_settings: Settings) -> None:
    base_pdf = _make_clean_pdf(
        creation_date="D:20261224120000Z",
        mod_date="D:20250101090000Z",  # earlier than creationDate
    )
    # Simulate an incremental append by adding a harmless comment + second %%EOF
    incremental_pdf = base_pdf + b"\n% appended incremental update\n%%EOF\n"

    with TestClient(app) as client:
        evidence_id = _upload_pdf(client, "updated.pdf", incremental_pdf)
        resp = client.post(f"/api/v1/evidence/{evidence_id}/analyze?mode=professional")
        assert resp.status_code == 200
        body = resp.json()

        assert body["authenticity_label"] == "review_recommended"
        rules = {f["rule_id"]: f for f in body["findings"]}

        assert rules["PDF_INCREMENTAL_UPDATES"]["status"] == "warning"
        assert "forms" in rules["PDF_INCREMENTAL_UPDATES"]["benign_explanation"].lower()

        assert rules["PDF_METADATA_DATES"]["status"] == "warning"
        assert "clock" in rules["PDF_METADATA_DATES"]["benign_explanation"].lower()


def test_embedded_attachment_and_active_js_detected_safely(isolated_settings: Settings) -> None:
    raw = _make_pdf_with_attachment_and_js()

    with TestClient(app) as client:
        evidence_id = _upload_pdf(client, "active.pdf", raw)
        resp = client.post(f"/api/v1/evidence/{evidence_id}/analyze?mode=professional")
        assert resp.status_code == 200
        body = resp.json()

        assert body["authenticity_label"] == "review_recommended"
        rules = {f["rule_id"]: f for f in body["findings"]}
        assert rules["PDF_EMBEDDED_FILES"]["status"] == "warning"
        assert "invoice_data.txt" in rules["PDF_EMBEDDED_FILES"]["observation"]
        assert rules["PDF_ACTIVE_CONTENT"]["status"] == "warning"
        assert rules["PDF_ACTIVE_CONTENT"]["technical_details"]["js_hits"] == 1
        assert rules["PDF_ACTIVE_CONTENT"]["technical_details"]["open_action_hits"] == 1


def test_digital_signature_presence_separated_from_validity(isolated_settings: Settings) -> None:
    raw = _make_pdf_with_signature_field()

    with TestClient(app) as client:
        evidence_id = _upload_pdf(client, "signed_field.pdf", raw)
        resp = client.post(f"/api/v1/evidence/{evidence_id}/analyze?mode=professional")
        assert resp.status_code == 200
        body = resp.json()

        rules = {f["rule_id"]: f for f in body["findings"]}
        sig_finding = rules["PDF_DIGITAL_SIGNATURES"]
        assert sig_finding["status"] == "inconclusive"
        assert sig_finding["technical_details"]["signature_present"] is True
        assert sig_finding["technical_details"]["cryptographic_verified"] is False


def test_encrypted_pdf_handled_safely_as_inconclusive(isolated_settings: Settings) -> None:
    raw = _make_encrypted_pdf("secret123")

    with TestClient(app) as client:
        evidence_id = _upload_pdf(client, "locked.pdf", raw)
        resp = client.post(f"/api/v1/evidence/{evidence_id}/analyze?mode=public")
        assert resp.status_code == 200
        body = resp.json()

        assert body["run"]["status"] == "partial"
        assert body["authenticity_label"] == "inconclusive"
        assert body["artifacts"] == []
        rules = {f["rule_id"]: f for f in body["findings"]}
        assert rules["PDF_ENCRYPTED"]["status"] == "inconclusive"


def test_malformed_pdf_handled_safely_by_analyzer(tmp_path: Path) -> None:
    corrupt_pdf = tmp_path / "corrupt.pdf"
    corrupt_pdf.write_bytes(b"%PDF-1.4\nthis is not valid pdf structure")

    output = PdfAnalyzer().analyze(
        file_path=corrupt_pdf,
        artifacts_dir=tmp_path / "artifacts",
    )
    assert output.status == "failed"
    assert output.findings[0].status == "error"
    assert output.findings[0].rule_id == "PDF_PARSE_ERROR"


def test_tampered_pdf_blocked_before_analysis_and_persistence(isolated_settings: Settings) -> None:
    raw = _make_clean_pdf()

    with TestClient(app) as client:
        evidence_id = _upload_pdf(client, "tamper_check.pdf", raw)
        vault_file = isolated_settings.vault_dir / f"{evidence_id}.pdf"
        os.chmod(vault_file, stat.S_IWRITE | stat.S_IREAD)
        vault_file.write_bytes(raw + b"%tamper")

        blocked = client.post(f"/api/v1/evidence/{evidence_id}/analyze")
        assert blocked.status_code == 409
        assert blocked.json()["error"]["code"] == "INTEGRITY_MISMATCH"
