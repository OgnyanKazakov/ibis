"""SQLite store for Jira create runs: backlog snapshot, per-item state and Jira keys.

Each write commits immediately, so a crash never loses a recorded key. The
runner marks an item ``in_progress`` before its create call and ``created``
right after, which keeps at most one item per run in an unknown state.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

ItemState = Literal["planned", "in_progress", "created", "failed", "skipped"]
RunStatus = Literal["pending", "running", "completed", "partial", "failed_preflight"]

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
"""


@dataclass
class ItemRecord:
    ordinal: int
    local_id: str
    kind: str
    state: ItemState
    jira_key: str | None = None
    error: str | None = None


@dataclass
class RunRecord:
    id: str
    label: str
    project_key: str
    flavor: str
    backlog_json: str
    status: RunStatus
    error: str | None
    created_at: str
    updated_at: str
    items: list[ItemRecord] = field(default_factory=list)


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class RunStore:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(SCHEMA)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            with conn:  # commit on success, roll back on error
                yield conn
        finally:
            conn.close()

    def create_run(
        self,
        *,
        run_id: str,
        label: str,
        project_key: str,
        flavor: str,
        backlog_json: str,
        items: Sequence[ItemRecord],
    ) -> None:
        now = _now()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO runs VALUES (?, ?, ?, ?, ?, 'pending', NULL, ?, ?)",
                (run_id, label, project_key, flavor, backlog_json, now, now),
            )
            conn.executemany(
                "INSERT INTO run_items VALUES (?, ?, ?, ?, ?, ?, ?)",
                [(run_id, i.ordinal, i.local_id, i.kind, i.state, i.jira_key, i.error) for i in items],
            )

    def get_run(self, run_id: str) -> RunRecord | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
            if row is None:
                return None
            items = conn.execute("SELECT * FROM run_items WHERE run_id = ? ORDER BY ordinal", (run_id,)).fetchall()
        return RunRecord(
            **{k: row[k] for k in row.keys()},
            items=[
                ItemRecord(
                    ordinal=i["ordinal"], local_id=i["local_id"], kind=i["kind"], state=i["state"],
                    jira_key=i["jira_key"], error=i["error"],
                )
                for i in items
            ],
        )

    def set_status(self, run_id: str, status: RunStatus, error: str | None = None) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE runs SET status = ?, error = ?, updated_at = ? WHERE id = ?", (status, error, _now(), run_id)
            )

    def mark_item(
        self, run_id: str, ordinal: int, state: ItemState, *, jira_key: str | None = None, error: str | None = None
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE run_items SET state = ?, jira_key = COALESCE(?, jira_key), error = ? "
                "WHERE run_id = ? AND ordinal = ?",
                (state, jira_key, error, run_id, ordinal),
            )
            conn.execute("UPDATE runs SET updated_at = ? WHERE id = ?", (_now(), run_id))

    def reset_running(self) -> int:
        """At startup: runs left 'running' by a dead process become resumable 'partial'."""
        with self._connect() as conn:
            cursor = conn.execute(
                "UPDATE runs SET status = 'partial', error = 'Interrupted (service restarted); resume to continue.', "
                "updated_at = ? WHERE status = 'running'",
                (_now(),),
            )
            return cursor.rowcount
