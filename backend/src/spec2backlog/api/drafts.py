"""Draft endpoints: create, list, read, save (optimistic revision check) and delete.

Status codes: 404 unknown draft, 409 stale save (body carries the current
draft), 413 request over 2 MB, 422 malformed body (e.g. a backlog that is not
a JSON object). The backlog itself is not validated here, by design.
"""

from __future__ import annotations

import logging

from dataclasses import asdict
from typing import Any

from fastapi import APIRouter, Depends, FastAPI, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from spec2backlog.logging_setup import log_event
from spec2backlog.storage.drafts import DraftNotFoundError, DraftRecord, DraftStep, DraftStore, StaleDraftError

MAX_DRAFT_BYTES = 2 * 1024 * 1024

router = APIRouter(prefix="/api/drafts", tags=["drafts"])
log = logging.getLogger("spec2backlog.drafts")


class RequestTooLargeError(Exception):
    pass


async def limit_body(request: Request) -> None:
    """Reject bodies over the limit, by header first and then by the bytes actually read."""
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > MAX_DRAFT_BYTES:
        raise RequestTooLargeError
    if len(await request.body()) > MAX_DRAFT_BYTES:  # body is cached for the model parser
        raise RequestTooLargeError


class DraftRunOut(BaseModel):
    id: str
    status: str
    created_at: str


class DraftProposalOut(BaseModel):
    id: str
    pass_: str = Field(serialization_alias="pass", validation_alias="pass_")
    epic_ids: list[str]
    rules_version: int | None
    prompt_version: int | None
    model: str | None
    created_at: str


class DraftOut(BaseModel):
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
    runs: list[DraftRunOut]
    proposals: list[DraftProposalOut] = Field(description="Provenance of each proposal, newest first.")


class DraftSummaryOut(BaseModel):
    id: str
    title: str
    project_key: str
    step: DraftStep
    revision: int
    updated_at: str


class DraftCreate(BaseModel):
    spec_text: str = ""
    project_key: str = ""
    extra_instructions: str | None = None
    title: str | None = Field(None, description="Defaults to the spec's first heading or line.")
    step: DraftStep = "spec"
    backlog: dict[str, Any] | None = Field(None, description="Stored as-is; not validated until used.")


class DraftSave(BaseModel):
    base_revision: int = Field(description="The revision this edit started from.")
    title: str = ""
    spec_text: str
    project_key: str
    extra_instructions: str | None = None
    step: DraftStep
    backlog: dict[str, Any] | None = None


def _store(request: Request) -> DraftStore:
    return request.app.state.drafts  # type: ignore[no-any-return]


def _out(record: DraftRecord) -> DraftOut:
    return DraftOut.model_validate(asdict(record))


@router.post("", response_model=DraftOut, status_code=201, dependencies=[Depends(limit_body)])
def create_draft(body: DraftCreate, request: Request) -> DraftOut:
    draft = _store(request).create(**body.model_dump())
    log_event(log, "draft.created", draft=draft.id, step=draft.step)
    return _out(draft)


@router.get("", response_model=list[DraftSummaryOut])
def list_drafts(request: Request) -> list[DraftSummaryOut]:
    return [DraftSummaryOut.model_validate(asdict(d)) for d in _store(request).list()]


@router.get("/{draft_id}", response_model=DraftOut)
def get_draft(draft_id: str, request: Request) -> DraftOut:
    return _out(_store(request).get(draft_id))


@router.put("/{draft_id}", response_model=DraftOut, dependencies=[Depends(limit_body)])
def save_draft(draft_id: str, body: DraftSave, request: Request) -> DraftOut:
    return _out(_store(request).save(draft_id, **body.model_dump()))


@router.delete("/{draft_id}", status_code=204)
def delete_draft(draft_id: str, request: Request) -> Response:
    _store(request).delete(draft_id)
    log_event(log, "draft.deleted", draft=draft_id)
    return Response(status_code=204)


def install_draft_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(DraftNotFoundError)
    async def _not_found(_: Request, exc: DraftNotFoundError) -> JSONResponse:
        return JSONResponse(status_code=404, content={"error": "draft_not_found", "message": f"No draft {exc}"})

    @app.exception_handler(StaleDraftError)
    async def _stale(_: Request, exc: StaleDraftError) -> JSONResponse:
        return JSONResponse(
            status_code=409,
            content={
                "error": "draft_conflict",
                "message": "The draft was changed elsewhere since you loaded it.",
                "current": _out(exc.current).model_dump(mode="json", by_alias=True),
            },
        )

    @app.exception_handler(RequestTooLargeError)
    async def _too_large(_: Request, __: RequestTooLargeError) -> JSONResponse:
        return JSONResponse(
            status_code=413,
            content={"error": "draft_too_large", "message": "Drafts are limited to 2 MB.", "limit": MAX_DRAFT_BYTES},
        )
