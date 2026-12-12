"""SQLite connection helpers. The schema is created idempotently on first use."""

# Native imports
import os
import sqlite3
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[3]
DEFAULT_DATABASE_PATH = Path("src") / "resources" / "db" / "katalog.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS cards (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    id TEXT NOT NULL UNIQUE,
    mode TEXT NOT NULL,
    source_type TEXT NOT NULL,
    title TEXT NOT NULL,
    summary TEXT NOT NULL,
    tags TEXT NOT NULL,
    created_at TEXT NOT NULL,
    data TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_cards_mode ON cards (mode);
CREATE INDEX IF NOT EXISTS idx_cards_source_type ON cards (source_type);
CREATE INDEX IF NOT EXISTS idx_cards_title ON cards (title);
CREATE INDEX IF NOT EXISTS idx_cards_created_at ON cards (created_at);
CREATE TABLE IF NOT EXISTS card_tags (
    card_id TEXT NOT NULL REFERENCES cards (id),
    tag TEXT NOT NULL,
    PRIMARY KEY (card_id, tag)
);
CREATE INDEX IF NOT EXISTS idx_card_tags_tag ON card_tags (tag);
CREATE TABLE IF NOT EXISTS card_followups (
    parent_id TEXT NOT NULL REFERENCES cards(id),
    result_id TEXT NOT NULL REFERENCES cards(id),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(parent_id,result_id),
    CHECK(parent_id <> result_id)
);
"""


def get_database_path() -> Path:
    """Resolve the database file from DATABASE_PATH. Relative paths are relative to backend/."""
    configured = os.getenv("DATABASE_PATH", "").strip()
    path = Path(configured) if configured else DEFAULT_DATABASE_PATH
    return path if path.is_absolute() else BACKEND_DIR / path


def connect() -> sqlite3.Connection:
    """Open a connection to the configured database, creating the file and schema if needed.

    The caller owns the connection and must close it.
    """
    path = get_database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    try:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.executescript(SCHEMA)
    except Exception:
        connection.close()
        raise
    return connection
