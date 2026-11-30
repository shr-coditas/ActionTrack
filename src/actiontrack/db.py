"""SQLite connection and schema (specs/02)."""
from __future__ import annotations

import sqlite3
from pathlib import Path

from .errors import RuntimeFailure

SCHEMA_VERSION = 1

_SCHEMA = """
CREATE TABLE meetings (
    id INTEGER PRIMARY KEY,
    source_file TEXT NOT NULL UNIQUE,
    file_name TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    title TEXT,
    meeting_date TEXT,
    date_source TEXT NOT NULL,
    has_attendees INTEGER NOT NULL,
    ingested_at TEXT NOT NULL
);
CREATE TABLE people (
    id INTEGER PRIMARY KEY,
    full_name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    first_name TEXT NOT NULL,
    last_name TEXT NOT NULL
);
CREATE TABLE meeting_attendees (
    meeting_id INTEGER NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
    person_id INTEGER NOT NULL REFERENCES people(id),
    PRIMARY KEY (meeting_id, person_id)
);
CREATE TABLE action_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    meeting_id INTEGER NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
    item_key TEXT NOT NULL,
    source_kind TEXT NOT NULL,
    line_no INTEGER,
    raw_text TEXT NOT NULL,
    owner_names TEXT NOT NULL,
    task TEXT NOT NULL,
    due_raw TEXT,
    due_date TEXT,
    status TEXT NOT NULL,
    done_source TEXT,
    completed_at TEXT,
    group_id INTEGER,
    superseded_by INTEGER,
    UNIQUE (meeting_id, item_key)
);
CREATE TABLE item_owners (
    item_id INTEGER NOT NULL REFERENCES action_items(id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    owner_raw TEXT,
    kind TEXT NOT NULL,
    person_id INTEGER REFERENCES people(id),
    candidates TEXT,
    PRIMARY KEY (item_id, position)
);
CREATE INDEX idx_item_owners_person ON item_owners(person_id);
CREATE INDEX idx_items_status_due ON action_items(status, due_date);
CREATE INDEX idx_items_group ON action_items(group_id);
"""


def connect(path: str | Path, create: bool) -> sqlite3.Connection:
    """Open the database. With create=False a missing file is an error (FR-GLOBAL-2)."""
    p = Path(path)
    if not create and not p.exists():
        raise RuntimeFailure(f'no database at {p}; run "actiontrack ingest <folder>" first')
    try:
        conn = sqlite3.connect(str(p))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        if version > SCHEMA_VERSION:
            conn.close()
            raise RuntimeFailure("database was created by a newer version of actiontrack")
        if version == 0:
            has_tables = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='action_items'").fetchone()
            if not has_tables:
                if not create:
                    raise RuntimeFailure(f"{p} is not an actiontrack database")
                with conn:
                    conn.executescript(_SCHEMA)
                    conn.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
        return conn
    except sqlite3.Error as exc:
        raise RuntimeFailure(f"cannot open database {p}: {exc}") from exc
