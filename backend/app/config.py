"""Central application configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

# Resolve project root: backend/app/config.py -> backend -> repo root
BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent

# Load backend/.env if present (real OS environment variables still take precedence)
load_dotenv(BACKEND_DIR / ".env")


def _get_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = int(raw.strip())
    except ValueError as exc:
        raise ValueError(f"Environment variable {name} must be an integer, got {raw!r}.") from exc
    if value <= 0:
        raise ValueError(f"Environment variable {name} must be greater than zero, got {value}.")
    return value


def _get_cors_origins() -> tuple[str, ...]:
    raw = os.getenv("CORS_ORIGINS", "http://127.0.0.1:5173,http://localhost:5173")
    origins = tuple(origin.strip() for origin in raw.split(",") if origin.strip())
    return origins


@dataclass(frozen=True)
class ResourceLimits:
    """Upload size and processing limits enforced across the platform."""

    max_image_bytes: int
    max_image_pixels: int
    max_pdf_bytes: int
    max_pdf_pages_processed: int
    max_pdf_thumbnail_pages: int
    max_pdf_render_dpi: int
    pdf_processing_timeout_seconds: int
    exiftool_timeout_seconds: int


@dataclass(frozen=True)
class Settings:
    app_name: str
    app_version: str
    environment: str
    api_host: str
    api_port: int
    cors_origins: tuple[str, ...]
    storage_dir: Path
    sqlite_filename: str
    exiftool_path: str | None
    limits: ResourceLimits

    @property
    def db_path(self) -> Path:
        return self.storage_dir / self.sqlite_filename

    @property
    def vault_dir(self) -> Path:
        return self.storage_dir / "vault"

    @property
    def artifacts_dir(self) -> Path:
        return self.storage_dir / "artifacts"

    @property
    def reports_dir(self) -> Path:
        return self.storage_dir / "reports"

    @property
    def relative_db_path(self) -> str:
        try:
            return self.db_path.resolve().relative_to(PROJECT_ROOT).as_posix()
        except ValueError:
            return self.db_path.name

    def ensure_storage_dirs(self) -> None:
        """Create local storage folders safely if they do not exist yet."""
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.vault_dir.mkdir(parents=True, exist_ok=True)
        self.artifacts_dir.mkdir(parents=True, exist_ok=True)
        self.reports_dir.mkdir(parents=True, exist_ok=True)


def load_settings() -> Settings:
    raw_storage = os.getenv("STORAGE_DIR", "storage").strip() or "storage"
    storage_path = Path(raw_storage)
    if not storage_path.is_absolute():
        storage_path = (PROJECT_ROOT / storage_path).resolve()

    raw_exiftool = os.getenv("EXIFTOOL_PATH", "").strip()
    exiftool_path = raw_exiftool if raw_exiftool else None

    return Settings(
        app_name=os.getenv("APP_NAME", "PROOF OF REALITY").strip(),
        app_version=os.getenv("APP_VERSION", "0.1.0").strip(),
        environment=os.getenv("ENVIRONMENT", "development").strip(),
        api_host=os.getenv("API_HOST", "127.0.0.1").strip(),
        api_port=_get_int("API_PORT", 8000),
        cors_origins=_get_cors_origins(),
        storage_dir=storage_path,
        sqlite_filename=os.getenv("SQLITE_FILENAME", "proof_of_reality.db").strip() or "proof_of_reality.db",
        exiftool_path=exiftool_path,
        limits=ResourceLimits(
            max_image_bytes=_get_int("MAX_IMAGE_BYTES", 25 * 1024 * 1024),
            max_image_pixels=_get_int("MAX_IMAGE_PIXELS", 40_000_000),
            max_pdf_bytes=_get_int("MAX_PDF_BYTES", 50 * 1024 * 1024),
            max_pdf_pages_processed=_get_int("MAX_PDF_PAGES_PROCESSED", 200),
            max_pdf_thumbnail_pages=_get_int("MAX_PDF_THUMBNAIL_PAGES", 10),
            max_pdf_render_dpi=_get_int("MAX_PDF_RENDER_DPI", 144),
            pdf_processing_timeout_seconds=_get_int("PDF_PROCESSING_TIMEOUT_SECONDS", 30),
            exiftool_timeout_seconds=_get_int("EXIFTOOL_TIMEOUT_SECONDS", 20),
        ),
    )


settings = load_settings()
