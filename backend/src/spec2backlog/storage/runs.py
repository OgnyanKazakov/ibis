"""SQLite store for Jira create runs: backlog snapshot, per-item state and Jira keys.

Each write commits immediately, so a crash never loses a recorded key. The
runner marks an item ``in_progress`` before its create call and ``created``
right after, which keeps at most one item per run in an unknown state.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from spec2backlog.storage.db import connect, init_db, now

ItemState = Literal["planned", "in_progress", "created", "failed", "skipped"]
RunStatus = Literal["pending", "running", "completed", "partial", "failed_preflight"]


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
    draft_id: str | None = None
    mapping_version: int | None = None
    mapping_json: str | None = None
    mapping_history: str | None = None  # JSON list of every mapping version the run was pinned to
    items: list[ItemRecord] = field(default_factory=list)


class RunStore:
    def __init__(self, path: Path) -> None:
        self.path = init_db(path)

    def _connect(self) -> AbstractContextManager[sqlite3.Connection]:
        return connect(self.path)

    def create_run(
        self,
        *,
        run_id: str,
        label: str,
        project_key: str,
        flavor: str,
        backlog_json: str,
        items: Sequence[ItemRecord],
        draft_id: str | None = None,
        mapping_version: int | None = None,
        mapping_json: str | None = None,
    ) -> None:
        stamp = now()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO runs (id, label, project_key, flavor, backlog_json, status, error, "
                "created_at, updated_at, draft_id, mapping_version, mapping_json, mapping_history) "
                "VALUES (?, ?, ?, ?, ?, 'pending', NULL, ?, ?, ?, ?, ?, ?)",
                (
                    run_id, label, project_key, flavor, backlog_json, stamp, stamp, draft_id,
                    mapping_version, mapping_json, json.dumps([mapping_version] if mapping_version is not None else []),
                ),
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
                "UPDATE runs SET status = ?, error = ?, updated_at = ? WHERE id = ?", (status, error, now(), run_id)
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
            conn.execute("UPDATE runs SET updated_at = ? WHERE id = ?", (now(), run_id))

    def set_mapping(self, run_id: str, version: int | None, mapping_json: str) -> None:
        """Re-pin a run's mapping, appending the version to its history when it changes."""
        with self._connect() as conn:
            row = conn.execute("SELECT mapping_history FROM runs WHERE id = ?", (run_id,)).fetchone()
            history: list[int] = json.loads(row["mapping_history"]) if row and row["mapping_history"] else []
            if version is not None and (not history or history[-1] != version):
                history.append(version)
            conn.execute(
                "UPDATE runs SET mapping_version = ?, mapping_json = ?, mapping_history = ?, updated_at = ? WHERE id = ?",
                (version, mapping_json, json.dumps(history), now(), run_id),
            )

    def reset_running(self) -> int:
        """At startup: runs left 'running' by a dead process become resumable 'partial'."""
        with self._connect() as conn:
            cursor = conn.execute(
                "UPDATE runs SET status = 'partial', error = 'Interrupted (service restarted); resume to continue.', "
                "updated_at = ? WHERE status = 'running'",
                (now(),),
            )
            return cursor.rowcount
