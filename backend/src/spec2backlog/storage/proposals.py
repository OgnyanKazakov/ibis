"""Provenance records: which Settings versions and model produced each proposal."""

from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from spec2backlog.storage.db import connect, init_db, now

Pass = Literal["epics", "tickets"]


@dataclass(frozen=True)
class ProposalRecord:
    id: str
    draft_id: str | None
    pass_: Pass
    epic_ids: list[str]
    rules_version: int | None
    prompt_version: int | None
    model: str | None
    created_at: str


def _row(r: sqlite3.Row) -> ProposalRecord:
    return ProposalRecord(
        id=r["id"],
        draft_id=r["draft_id"],
        pass_=r["pass"],
        epic_ids=json.loads(r["epic_ids_json"]),
        rules_version=r["rules_version"],
        prompt_version=r["prompt_version"],
        model=r["model"],
        created_at=r["created_at"],
    )


class ProposalLog:
    def __init__(self, path: Path) -> None:
        self.path = init_db(path)

    def _connect(self) -> AbstractContextManager[sqlite3.Connection]:
        return connect(self.path)

    def record(
        self,
        *,
        pass_: Pass,
        draft_id: str | None,
        epic_ids: list[str],
        rules_version: int | None,
        prompt_version: int | None,
        model: str | None,
    ) -> ProposalRecord:
        record_id = uuid.uuid4().hex[:12]
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO proposal_events (id, draft_id, pass, epic_ids_json, rules_version, prompt_version, "
                "model, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (record_id, draft_id, pass_, json.dumps(epic_ids), rules_version, prompt_version, model, now()),
            )
            row = conn.execute("SELECT * FROM proposal_events WHERE id = ?", (record_id,)).fetchone()
        return _row(row)

    def for_draft(self, draft_id: str) -> list[ProposalRecord]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM proposal_events WHERE draft_id = ? ORDER BY created_at DESC, rowid DESC", (draft_id,)
            ).fetchall()
        return [_row(r) for r in rows]
