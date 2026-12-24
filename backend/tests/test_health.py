"""Tests for Milestone 1 skeleton, database initialization, and /api/v1/health."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import settings
from app.main import app
from app.schemas.health import ToolStatus


def _fake_tools(exiftool_available: bool = False, pillow_available: bool = True) -> dict[str, ToolStatus]:
    return {
        "pillow": ToolStatus(available=pillow_available, required=True, version="10.0.0" if pillow_available else None),
        "opencv": ToolStatus(available=True, required=True, version="4.10.0"),
        "pymupdf": ToolStatus(available=True, required=True, version="1.24.0"),
        "reportlab": ToolStatus(available=True, required=True, version="4.2.0"),
        "exiftool": ToolStatus(
            available=exiftool_available,
            required=False,
            version="12.90" if exiftool_available else None,
            details=None if exiftool_available else "Optional: ExifTool not found on PATH.",
        ),
    }


def test_root_endpoint() -> None:
    with TestClient(app) as client:
        response = client.get("/")
    assert response.status_code == 200
    body = response.json()
    assert body["health"] == "/api/v1/health"
    assert body["docs"] == "/docs"


def test_health_endpoint_structure_and_limits() -> None:
    with TestClient(app) as client:
        response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()

    assert body["status"] in {"ok", "degraded"}
    assert body["database"]["status"] == "connected"
    assert set(body["tools"].keys()) == {"pillow", "opencv", "pymupdf", "reportlab", "exiftool"}
    assert body["tools"]["exiftool"]["required"] is False

    limits = body["limits"]
    assert limits["max_image_bytes"] == 25 * 1024 * 1024
    assert limits["max_image_pixels"] > 0
    assert limits["max_pdf_bytes"] == 50 * 1024 * 1024
    assert limits["max_pdf_thumbnail_pages"] == 10
    assert limits["max_pdf_pages_processed"] > 0


def test_startup_initializes_sqlite_tables() -> None:
    with TestClient(app):
        assert Path(settings.db_path).exists()
        conn = sqlite3.connect(str(settings.db_path))
        try:
            rows = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%';"
            ).fetchall()
        finally:
            conn.close()

    table_names = {row[0] for row in rows}
    expected = {
        "cases",
        "evidence_items",
        "evidence_events",
        "analysis_runs",
        "findings",
        "metadata_entries",
        "derived_artifacts",
        "truth_trail_links",
        "reports",
        "copilot_messages",
    }
    assert expected.issubset(table_names)


def test_health_stays_ok_when_optional_exiftool_is_missing(monkeypatch) -> None:
    monkeypatch.setattr("app.api.health.check_all_tools", lambda configured_exiftool_path=None: _fake_tools(exiftool_available=False))
    monkeypatch.setattr("app.api.health.check_database_connection", lambda _path: (True, None))

    with TestClient(app) as client:
        response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["tools"]["exiftool"]["available"] is False


def test_health_is_degraded_when_required_tool_is_missing(monkeypatch) -> None:
    monkeypatch.setattr("app.api.health.check_all_tools", lambda configured_exiftool_path=None: _fake_tools(pillow_available=False))
    monkeypatch.setattr("app.api.health.check_database_connection", lambda _path: (True, None))

    with TestClient(app) as client:
        response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "degraded"
    assert body["tools"]["pillow"]["available"] is False


def test_health_is_degraded_when_database_check_fails(monkeypatch) -> None:
    monkeypatch.setattr("app.api.health.check_all_tools", lambda configured_exiftool_path=None: _fake_tools(exiftool_available=True))
    monkeypatch.setattr("app.api.health.check_database_connection", lambda _path: (False, "Simulated DB failure"))

    with TestClient(app) as client:
        response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "degraded"
    assert body["database"]["status"] == "error"
    assert "Simulated DB failure" in body["database"]["error"]
