"""Settings endpoints: versioned breakdown rules, prompts and Jira mapping.

Status codes: 404 unknown document or version, 409 stale save (body carries the
active version), 413 content over 200 KB, 422 invalid content (body lists the
problems by field).
"""

from __future__ import annotations

import logging

from dataclasses import asdict
from typing import Any

from fastapi import APIRouter, FastAPI, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from spec2backlog.logging_setup import log_event
from spec2backlog.versions.diff import as_text, line_diff
from spec2backlog.versions.store import (
    ConfigStore,
    ConfigTooLargeError,
    ConfigVersion,
    StaleConfigError,
    UnknownDocumentError,
    VersionNotFoundError,
    check_document,
)
from spec2backlog.versions.validation import InvalidConfigError

router = APIRouter(prefix="/api/settings", tags=["settings"])
log = logging.getLogger("spec2backlog.settings")


class VersionOut(BaseModel):
    document: str
    version: int
    content: Any
    author: str
    note: str | None
    created_at: str


class VersionMeta(BaseModel):
    document: str
    version: int
    author: str
    note: str | None
    created_at: str


class SaveRequest(BaseModel):
    base_version: int = Field(description="The version this edit started from.")
    author: str
    note: str | None = None
    content: Any = Field(description="Text for rules and prompts; an object for jira_mapping.")


class RestoreRequest(BaseModel):
    base_version: int
    author: str


class DiffOut(BaseModel):
    document: str
    from_version: int
    to_version: int
    lines: list[dict[str, str]]


def _store(request: Request) -> ConfigStore:
    return request.app.state.config  # type: ignore[no-any-return]


def _out(v: ConfigVersion) -> VersionOut:
    return VersionOut.model_validate(asdict(v))


def _meta(v: ConfigVersion) -> VersionMeta:
    return VersionMeta.model_validate({k: getattr(v, k) for k in VersionMeta.model_fields})


@router.get("", response_model=list[VersionMeta])
def list_documents(request: Request) -> list[VersionMeta]:
    return [_meta(v) for v in _store(request).summary()]


@router.get("/{document}", response_model=VersionOut)
def get_active(document: str, request: Request) -> VersionOut:
    return _out(_store(request).require_active(check_document(document)))


@router.put("/{document}", response_model=VersionOut, status_code=201)
def save(document: str, body: SaveRequest, request: Request) -> VersionOut:
    saved = _store(request).save(
        check_document(document), base_version=body.base_version, author=body.author, note=body.note, content=body.content
    )
    log_event(log, "settings.saved", document=saved.document, version=saved.version, author=saved.author)
    return _out(saved)


@router.get("/{document}/versions", response_model=list[VersionMeta])
def history(document: str, request: Request) -> list[VersionMeta]:
    return [_meta(v) for v in _store(request).history(check_document(document))]


@router.get("/{document}/versions/{version}", response_model=VersionOut)
def get_version(document: str, version: int, request: Request) -> VersionOut:
    return _out(_store(request).get(check_document(document), version))


@router.post("/{document}/versions/{version}/restore", response_model=VersionOut, status_code=201)
def restore(document: str, version: int, body: RestoreRequest, request: Request) -> VersionOut:
    saved = _store(request).restore(check_document(document), version, base_version=body.base_version, author=body.author)
    log_event(log, "settings.restored", document=saved.document, version=saved.version, restored=version, author=saved.author)
    return _out(saved)


@router.get("/{document}/diff", response_model=DiffOut)
def diff(document: str, request: Request, from_: int = Query(alias="from"), to: int | None = None) -> DiffOut:
    store = _store(request)
    doc = check_document(document)
    to_version = to if to is not None else store.require_active(doc).version
    before, after = store.get(doc, from_), store.get(doc, to_version)
    lines = line_diff(as_text(before.content), as_text(after.content))
    return DiffOut(document=doc, from_version=from_, to_version=to_version, lines=[dict(line) for line in lines])


def install_settings_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(UnknownDocumentError)
    async def _unknown(_: Request, exc: UnknownDocumentError) -> JSONResponse:
        return JSONResponse(status_code=404, content={"error": "unknown_document", "message": f"No settings document {exc}"})

    @app.exception_handler(VersionNotFoundError)
    async def _missing(_: Request, exc: VersionNotFoundError) -> JSONResponse:
        return JSONResponse(status_code=404, content={"error": "version_not_found", "message": str(exc)})

    @app.exception_handler(StaleConfigError)
    async def _stale(_: Request, exc: StaleConfigError) -> JSONResponse:
        return JSONResponse(
            status_code=409,
            content={
                "error": "settings_conflict",
                "message": "Someone saved a newer version since you loaded this one.",
                "current": _out(exc.current).model_dump(mode="json"),
            },
        )

    @app.exception_handler(InvalidConfigError)
    async def _invalid(_: Request, exc: InvalidConfigError) -> JSONResponse:
        return JSONResponse(
            status_code=422, content={"error": "invalid_settings", "message": str(exc), "problems": exc.problems}
        )

    @app.exception_handler(ConfigTooLargeError)
    async def _large(_: Request, exc: ConfigTooLargeError) -> JSONResponse:
        return JSONResponse(status_code=413, content={"error": "settings_too_large", "message": str(exc)})
