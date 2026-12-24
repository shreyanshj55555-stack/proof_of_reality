"""Check real availability and versions of Python dependencies and optional ExifTool."""

from __future__ import annotations

import importlib
import shutil
import subprocess
from pathlib import Path

from app.schemas.health import ToolStatus


def _check_python_module(module_name: str, version_attr: str = "__version__") -> ToolStatus:
    try:
        module = importlib.import_module(module_name)
    except ImportError as exc:
        return ToolStatus(
            available=False,
            required=True,
            version=None,
            details=f"Python package '{module_name}' is not installed ({exc}).",
        )
    except Exception as exc:
        return ToolStatus(
            available=False,
            required=True,
            version=None,
            details=f"Could not import '{module_name}': {exc}",
        )

    version = getattr(module, version_attr, None)
    # PyMuPDF exposes its version via fitz.VersionBind as well as __version__
    if module_name == "fitz" and not isinstance(version, str):
        version_bind = getattr(module, "VersionBind", None)
        if isinstance(version_bind, str):
            version = version_bind
    version_str = str(version) if version is not None else None

    return ToolStatus(
        available=True,
        required=True,
        version=version_str,
        details=None,
    )


def _check_exiftool(configured_path: str | None = None, timeout_seconds: int = 5) -> ToolStatus:
    """Check optional ExifTool availability safely using shell=False."""
    executable: str | None = None
    if configured_path:
        candidate = Path(configured_path)
        if candidate.is_file():
            executable = str(candidate)
        else:
            return ToolStatus(
                available=False,
                required=False,
                version=None,
                details=(
                    f"Optional: configured EXIFTOOL_PATH '{configured_path}' was not found. "
                    "The app still works using Pillow and PyMuPDF."
                ),
            )
    else:
        executable = shutil.which("exiftool")

    if not executable:
        return ToolStatus(
            available=False,
            required=False,
            version=None,
            details=(
                "Optional: ExifTool was not found on PATH. "
                "The app still works using Pillow and PyMuPDF."
            ),
        )

    try:
        result = subprocess.run(
            [executable, "-ver"],
            capture_output=True,
            text=True,
            shell=False,
            timeout=timeout_seconds,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return ToolStatus(
            available=False,
            required=False,
            version=None,
            details=(
                f"Optional: ExifTool could not be executed ({exc}). "
                "The app still works using Pillow and PyMuPDF."
            ),
        )

    if result.returncode != 0:
        return ToolStatus(
            available=False,
            required=False,
            version=None,
            details=(
                f"Optional: ExifTool exited with code {result.returncode}. "
                "The app still works using Pillow and PyMuPDF."
            ),
        )

    version = result.stdout.strip() or None
    return ToolStatus(
        available=True,
        required=False,
        version=version,
        details=f"Detected at {executable}",
    )


def check_all_tools(configured_exiftool_path: str | None = None) -> dict[str, ToolStatus]:
    """Return real status of required forensic Python packages and optional ExifTool."""
    return {
        "pillow": _check_python_module("PIL"),
        "opencv": _check_python_module("cv2"),
        "pymupdf": _check_python_module("fitz"),
        "reportlab": _check_python_module("reportlab"),
        "exiftool": _check_exiftool(configured_path=configured_exiftool_path),
    }
