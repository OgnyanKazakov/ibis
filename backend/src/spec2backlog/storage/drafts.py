"""SQLite store for TL drafts: the pasted PRD, the step reached and the backlog being edited.

The backlog is stored as unvalidated JSON, so a half-edited draft (empty
summary, ticket with no acceptance criteria) still autosaves. Validation
happens where it matters: proposing tickets, planning and running.

Writes are optimistic: a save names the revision it was based on, and a
stale save is rejected instead of silently overwriting another tab's work.
"""

from __future__ import annotations

import json
import re
import sqlite3
import uuid
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from spec2backlog.storage.db import connect, init_db, now

DraftStep = Literal["spec", "epics", "tickets", "plan", "results"]
TITLE_MAX = 80
UNTITLED = "Untitled draft"


class DraftNotFoundError(LookupError):
    pass


class StaleDraftError(Exception):
    def __init__(self, current: DraftRecord) -> None:
        super().__init__(f"Draft {current.id} is at revision {current.revision}")
        self.current = current


@dataclass
class DraftRun:
    id: str
    status: str
    created_at: str


@dataclass
class DraftProposal:
    id: str
    pass_: str
    epic_ids: list[str]
    rules_version: int | None
    prompt_version: int | None
    model: str | None
    created_at: str


@dataclass
class DraftRecord:
    id: str
    title: str
    spec_text: str
    project_key: str
    extra_instructions: str | None
    step: DraftStep
    backlog: dict[str, Any] | None
    revision: int
    created_at: str
    updated_at: str
    runs: list[DraftRun] = field(default_factory=list)
    proposals: list[DraftProposal] = field(default_factory=list)


@dataclass
class DraftSummary:
    id: str
    title: str
    project_key: str
    step: DraftStep
    revision: int
    updated_at: str


def title_from_spec(spec_text: str) -> str:
    """First markdown heading, else first non-empty line, cut to 80 characters."""
    lines = [line.strip() for line in spec_text.splitlines() if line.strip()]
    for line in lines:
        if line.startswith("#"):
            heading = re.sub(r"^#+\s*", "", line).strip()
            if heading:
                return heading[:TITLE_MAX]
    return lines[0][:TITLE_MAX] if lines else UNTITLED


class DraftStore:
    def __init__(self, path: Path) -> None:
        self.path = init_db(path)

    def _connect(self) -> AbstractContextManager[sqlite3.Connection]:
        return connect(self.path)

    def create(
        self,
        *,
        spec_text: str,
        project_key: str,
        extra_instructions: str | None = None,
        title: str | None = None,
        step: DraftStep = "spec",
        backlog: dict[str, Any] | None = None,
    ) -> DraftRecord:
        draft_id = uuid.uuid4().hex[:12]
        stamp = now()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO drafts (id, title, spec_text, project_key, extra_instructions, step, backlog_json, "
                "revision, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?)",
                (
                    draft_id,
                    (title or "").strip()[:TITLE_MAX] or title_from_spec(spec_text),
                    spec_text,
                    project_key,
                    extra_instructions,
                    step,
                    _dump(backlog),
                    stamp,
                    stamp,
                ),
            )
        return self.get(draft_id)

    def get(self, draft_id: str) -> DraftRecord:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM drafts WHERE id = ?", (draft_id,)).fetchone()
            if row is None:
                raise DraftNotFoundError(draft_id)
            runs = conn.execute(
                "SELECT id, status, created_at FROM runs WHERE draft_id = ? ORDER BY created_at DESC, rowid DESC",
                (draft_id,),
            ).fetchall()
            proposals = conn.execute(
                "SELECT * FROM proposal_events WHERE draft_id = ? ORDER BY created_at DESC, rowid DESC", (draft_id,)
            ).fetchall()
        return DraftRecord(
            id=row["id"],
            title=row["title"],
            spec_text=row["spec_text"],
            project_key=row["project_key"],
            extra_instructions=row["extra_instructions"],
            step=row["step"],
            backlog=json.loads(row["backlog_json"]) if row["backlog_json"] else None,
            revision=row["revision"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            runs=[DraftRun(id=r["id"], status=r["status"], created_at=r["created_at"]) for r in runs],
            proposals=[
                DraftProposal(
                    id=p["id"],
                    pass_=p["pass"],
                    epic_ids=json.loads(p["epic_ids_json"]),
                    rules_version=p["rules_version"],
                    prompt_version=p["prompt_version"],
                    model=p["model"],
                    created_at=p["created_at"],
                )
                for p in proposals
            ],
        )

    def exists(self, draft_id: str) -> bool:
        with self._connect() as conn:
            return conn.execute("SELECT 1 FROM drafts WHERE id = ?", (draft_id,)).fetchone() is not None

    def list(self) -> list[DraftSummary]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, title, project_key, step, revision, updated_at FROM drafts "
                "ORDER BY updated_at DESC, rowid DESC"
            ).fetchall()
        return [DraftSummary(**{k: r[k] for k in r.keys()}) for r in rows]

    def save(
        self,
        draft_id: str,
        *,
        base_revision: int,
        title: str,
        spec_text: str,
        project_key: str,
        extra_instructions: str | None,
        step: DraftStep,
        backlog: dict[str, Any] | None,
    ) -> DraftRecord:
        with self._connect() as conn:
            cursor = conn.execute(
                "UPDATE drafts SET title = ?, spec_text = ?, project_key = ?, extra_instructions = ?, step = ?, "
                "backlog_json = ?, revision = revision + 1, updated_at = ? WHERE id = ? AND revision = ?",
                (
                    title.strip()[:TITLE_MAX] or title_from_spec(spec_text),
                    spec_text,
                    project_key,
                    extra_instructions,
                    step,
                    _dump(backlog),
                    now(),
                    draft_id,
                    base_revision,
                ),
            )
            updated = cursor.rowcount == 1
        current = self.get(draft_id)  # raises DraftNotFoundError for an unknown draft
        if not updated:
            raise StaleDraftError(current)
        return current

    def delete(self, draft_id: str) -> None:
        """Delete the draft. Its run records stay: they are the record of what was created in Jira."""
        with self._connect() as conn:
            if conn.execute("DELETE FROM drafts WHERE id = ?", (draft_id,)).rowcount == 0:
                raise DraftNotFoundError(draft_id)


def _dump(backlog: dict[str, Any] | None) -> str | None:
    return None if backlog is None else json.dumps(backlog, ensure_ascii=False)
