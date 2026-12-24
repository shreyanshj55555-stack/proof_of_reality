"""SQLite connection helper with safe local defaults."""

from __future__ import annotations

import sqlite3
from pathlib import Path


def get_connection(db_path: Path) -> sqlite3.Connection:
    """Open a SQLite connection with foreign keys, WAL mode, and busy timeout."""
    conn = sqlite3.connect(str(db_path), timeout=5.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    return conn


def check_database_connection(db_path: Path) -> tuple[bool, str | None]:
    """Run a lightweight connectivity check against SQLite."""
    if not db_path.exists():
        return False, "Database file does not exist yet."
    try:
        conn = get_connection(db_path)
        try:
            conn.execute("SELECT 1;").fetchone()
        finally:
            conn.close()
        return True, None
    except sqlite3.Error as exc:
        return False, f"SQLite error: {exc}"
