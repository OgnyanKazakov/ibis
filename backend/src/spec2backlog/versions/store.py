"""Versioned settings documents in SQLite.

Each document has its own version sequence starting at 1; the newest version is
the active one. Saving names the version it was based on and is rejected when
that is no longer the newest, so two architects can't overwrite each other.
Versions are never changed or deleted: a restore is a new version.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from spec2backlog.storage.db import connect, init_db, now
from spec2backlog.versions.validation import DOCUMENTS, Document, InvalidConfigError, validate_content

MAX_CONTENT_BYTES = 200 * 1024
AUTHOR_MAX = 80
NOTE_MAX = 200


class UnknownDocumentError(LookupError):
    pass


class VersionNotFoundError(LookupError):
    pass


class StaleConfigError(Exception):
    def __init__(self, current: ConfigVersion) -> None:
        super().__init__(f"{current.document} is at version {current.version}")
        self.current = current


class ConfigTooLargeError(ValueError):
    pass


@dataclass(frozen=True)
class ConfigVersion:
    document: str
    version: int
    content: Any
    author: str
    note: str | None
    created_at: str


def check_document(document: str) -> Document:
    if document not in DOCUMENTS:
        raise UnknownDocumentError(document)
    return document  # type: ignore[return-value]


def _row(row: sqlite3.Row) -> ConfigVersion:
    return ConfigVersion(
        document=row["document"],
        version=row["version"],
        content=json.loads(row["content_json"]),
        author=row["author"],
        note=row["note"],
        created_at=row["created_at"],
    )


class ConfigStore:
    def __init__(self, path: Path) -> None:
        self.path = init_db(path)

    def _connect(self) -> AbstractContextManager[sqlite3.Connection]:
        return connect(self.path)

    # --- Reads ----------------------------------------------------------------

    def active(self, document: str) -> ConfigVersion | None:
        check_document(document)
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM config_versions WHERE document = ? ORDER BY version DESC LIMIT 1", (document,)
            ).fetchone()
        return _row(row) if row else None

    def require_active(self, document: str) -> ConfigVersion:
        version = self.active(document)
        if version is None:
            raise VersionNotFoundError(f"{document} has no versions")
        return version

    def active_many(self, documents: tuple[str, ...]) -> dict[str, ConfigVersion]:
        """Active versions of several documents, read in one transaction (a consistent snapshot)."""
        for d in documents:
            check_document(d)
        out: dict[str, ConfigVersion] = {}
        with self._connect() as conn:
            for document in documents:
                row = conn.execute(
                    "SELECT * FROM config_versions WHERE document = ? ORDER BY version DESC LIMIT 1", (document,)
                ).fetchone()
                if row is None:
                    raise VersionNotFoundError(f"{document} has no versions")
                out[document] = _row(row)
        return out

    def summary(self) -> list[ConfigVersion]:
        return [v for d in DOCUMENTS if (v := self.active(d)) is not None]

    def get(self, document: str, version: int) -> ConfigVersion:
        check_document(document)
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM config_versions WHERE document = ? AND version = ?", (document, version)
            ).fetchone()
        if row is None:
            raise VersionNotFoundError(f"{document} has no version {version}")
        return _row(row)

    def history(self, document: str) -> list[ConfigVersion]:
        check_document(document)
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM config_versions WHERE document = ? ORDER BY version DESC", (document,)
            ).fetchall()
        return [_row(r) for r in rows]

    # --- Writes ---------------------------------------------------------------

    def save(
        self, document: str, *, base_version: int, author: str, content: Any, note: str | None = None
    ) -> ConfigVersion:
        doc = check_document(document)
        author = (author or "").strip()
        note = (note or "").strip() or None
        problems = []
        if not author:
            problems.append({"field": "author", "message": "an author name is required"})
        elif len(author) > AUTHOR_MAX:
            problems.append({"field": "author", "message": f"at most {AUTHOR_MAX} characters"})
        if note and len(note) > NOTE_MAX:
            problems.append({"field": "note", "message": f"at most {NOTE_MAX} characters"})
        if problems:
            raise InvalidConfigError(problems)
        normalized = validate_content(doc, content)
        return self._insert(doc, base_version, normalized, author, note)

    def restore(self, document: str, version: int, *, base_version: int, author: str) -> ConfigVersion:
        old = self.get(document, version)
        return self.save(
            document, base_version=base_version, author=author, content=old.content, note=f"Restored version {version}"
        )

    def seed(self, document: str, content: Any, note: str) -> bool:
        """Create version 1 by ``seed`` if the document has no versions. Returns True if it seeded."""
        doc = check_document(document)
        if self.active(doc) is not None:
            return False
        normalized = validate_content(doc, content)
        try:
            self._insert(doc, 0, normalized, "seed", note)
        except StaleConfigError:  # another process seeded first
            return False
        return True

    def _insert(self, document: str, base_version: int, content: Any, author: str, note: str | None) -> ConfigVersion:
        content_json = json.dumps(content, ensure_ascii=False)
        if len(content_json.encode()) > MAX_CONTENT_BYTES:
            raise ConfigTooLargeError(f"{document} versions are limited to {MAX_CONTENT_BYTES // 1024} KB")
        try:
            with self._connect() as conn:
                row = conn.execute(
                    "SELECT MAX(version) AS v FROM config_versions WHERE document = ?", (document,)
                ).fetchone()
                if (row["v"] or 0) != base_version:
                    raise _Stale
                conn.execute(
                    "INSERT INTO config_versions (document, version, content_json, author, note, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (document, base_version + 1, content_json, author, note, now()),
                )
        except (_Stale, sqlite3.IntegrityError):  # IntegrityError: a concurrent insert won the race
            raise StaleConfigError(self.require_active(document)) from None
        return self.get(document, base_version + 1)


class _Stale(Exception):
    pass
