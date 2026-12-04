"""The shared SQLite file: connection helper, schema and in-place migrations.

Runs and drafts live in the same file (``DATABASE_PATH``). Every store calls
``init_db`` when it opens, so either store can be opened first, and a file
created by an older version gains the new tables and columns.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    label TEXT NOT NULL UNIQUE,
    project_key TEXT NOT NULL,
    flavor TEXT NOT NULL,
    backlog_json TEXT NOT NULL,
    status TEXT NOT NULL,
    error TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS run_items (
    run_id TEXT NOT NULL REFERENCES runs(id),
    ordinal INTEGER NOT NULL,
    local_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    state TEXT NOT NULL,
    jira_key TEXT,
    error TEXT,
    PRIMARY KEY (run_id, ordinal)
);
CREATE TABLE IF NOT EXISTS config_versions (
    document TEXT NOT NULL,
    version INTEGER NOT NULL,
    content_json TEXT NOT NULL,
    author TEXT NOT NULL,
    note TEXT,
    created_at TEXT NOT NULL,
    PRIMARY KEY (document, version)
);
CREATE TABLE IF NOT EXISTS proposal_events (
    id TEXT PRIMARY KEY,
    draft_id TEXT,
    pass TEXT NOT NULL,
    epic_ids_json TEXT NOT NULL,
    rules_version INTEGER,
    prompt_version INTEGER,
    model TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS proposal_events_draft ON proposal_events(draft_id);
CREATE TABLE IF NOT EXISTS drafts (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    spec_text TEXT NOT NULL,
    project_key TEXT NOT NULL,
    extra_instructions TEXT,
    step TEXT NOT NULL,
    backlog_json TEXT,
    revision INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="microseconds")


@contextmanager
def connect(path: Path) -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        with conn:  # commit on success, roll back on error
            yield conn
    finally:
        conn.close()


def init_db(path: Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with connect(path) as conn:
        conn.executescript(SCHEMA)
        run_columns = {row["name"] for row in conn.execute("PRAGMA table_info(runs)")}
        for column, kind in (("draft_id", "TEXT"), ("mapping_version", "INTEGER"), ("mapping_json", "TEXT"), ("mapping_history", "TEXT")):
            if column not in run_columns:  # databases created by earlier milestones
                conn.execute(f"ALTER TABLE runs ADD COLUMN {column} {kind}")
        conn.execute("CREATE INDEX IF NOT EXISTS runs_draft_id ON runs(draft_id)")
    return path
