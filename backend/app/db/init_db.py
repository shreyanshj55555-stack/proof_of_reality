"""Initialize SQLite schema safely (idempotent CREATE TABLE IF NOT EXISTS)."""

from __future__ import annotations

from pathlib import Path

from app.db.database import get_connection

SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


def init_database(db_path: Path) -> None:
    """Create the database file and apply schema.sql if tables are missing."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    conn = get_connection(db_path)
    try:
        conn.executescript(schema_sql)
        conn.commit()
    finally:
        conn.close()
