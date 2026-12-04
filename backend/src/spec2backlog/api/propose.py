"""Proposal endpoints. The TL's edited draft travels in the request body; the only
thing stored is a provenance record (Settings versions and model) per proposal.

Status codes: 422 invalid input, 413 prompt exceeds the context window,
502 the model failed (pass 1), 200 with ``failures`` for partial pass-2 results.
"""

from __future__ import annotations

import logging
import time

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from spec2backlog.llm import LLMValidationError, ModelUnavailableError
from spec2backlog.logging_setup import log_event
from spec2backlog.llm.fake import FakeScriptExhausted
from spec2backlog.proposal.budget import ContextBudgetError
from spec2backlog.proposal.service import EpicsProposal, ProposalInputError, ProposalService, TicketsProposal
from spec2backlog.proposal.templates import TemplateError
from spec2backlog.schema import Backlog
from spec2backlog.storage.drafts import DraftNotFoundError, DraftStore
from spec2backlog.storage.proposals import ProposalLog

router = APIRouter(prefix="/api/propose", tags=["propose"])
log = logging.getLogger("spec2backlog.proposal")


class EpicsRequest(BaseModel):
    spec_text: str = Field(description="The pasted PRD, markdown or plain text.")
    project_key: str = Field(description="Target Jira project key.")
    extra_instructions: str | None = Field(None, description='Optional guidance, e.g. "mobile only".')
    draft_id: str | None = Field(None, description="Record this proposal on the draft's history.")


class TicketsRequest(BaseModel):
    spec_text: str
    backlog: Backlog = Field(description="The draft after the TL's edits; epics may already hold tickets.")
    extra_instructions: str | None = None
    epic_ids: list[str] | None = Field(None, description="Only (re)generate these epics; default all.")
    draft_id: str | None = Field(None, description="Record this proposal on the draft's history.")


def _service(request: Request) -> ProposalService:
    return request.app.state.proposals  # type: ignore[no-any-return]


def _check_draft(request: Request, draft_id: str | None) -> None:
    drafts: DraftStore = request.app.state.drafts
    if draft_id is not None and not drafts.exists(draft_id):
        raise DraftNotFoundError(draft_id)  # 404 before any model call


def _log(request: Request) -> ProposalLog:
    return request.app.state.proposal_log  # type: ignore[no-any-return]


@router.post("/epics", response_model=EpicsProposal)
async def propose_epics(body: EpicsRequest, request: Request) -> EpicsProposal:
    _check_draft(request, body.draft_id)
    started = time.perf_counter()
    result = await _service(request).propose_epics(
        spec_text=body.spec_text, project_key=body.project_key, extra_instructions=body.extra_instructions
    )
    _log(request).record(
        pass_="epics",
        draft_id=body.draft_id,
        epic_ids=[],
        rules_version=result.versions.rules if result.versions else None,
        prompt_version=result.versions.prompt if result.versions else None,
        model=result.model,
    )
    log_event(
        log,
        "proposal",
        **{"pass": "epics"},
        epics=len(result.epics),
        open_questions=len(result.open_questions),
        failed=0,
        duration_ms=round((time.perf_counter() - started) * 1000),
        draft=body.draft_id,
        rules_version=result.versions.rules if result.versions else None,
        prompt_version=result.versions.prompt if result.versions else None,
    )
    return result


@router.post("/tickets", response_model=TicketsProposal)
async def propose_tickets(body: TicketsRequest, request: Request) -> TicketsProposal:
    _check_draft(request, body.draft_id)
    started = time.perf_counter()
    result = await _service(request).propose_tickets(
        spec_text=body.spec_text,
        backlog=body.backlog,
        extra_instructions=body.extra_instructions,
        epic_ids=body.epic_ids,
    )
    _log(request).record(
        pass_="tickets",
        draft_id=body.draft_id,
        epic_ids=list(body.epic_ids) if body.epic_ids is not None else [e.local_id for e in body.backlog.epics],
        rules_version=result.versions.rules if result.versions else None,
        prompt_version=result.versions.prompt if result.versions else None,
        model=result.model,
    )
    log_event(
        log,
        "proposal",
        **{"pass": "tickets"},
        epics=len(body.epic_ids) if body.epic_ids is not None else len(body.backlog.epics),
        tickets=sum(len(e.tickets) for e in result.backlog.epics),
        failed=len(result.failures),
        duration_ms=round((time.perf_counter() - started) * 1000),
        draft=body.draft_id,
        rules_version=result.versions.rules if result.versions else None,
        prompt_version=result.versions.prompt if result.versions else None,
    )
    return result


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ProposalInputError)
    async def _input(_: Request, exc: ProposalInputError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"error": "invalid_input", "message": str(exc)})

    @app.exception_handler(ContextBudgetError)
    async def _budget(_: Request, exc: ContextBudgetError) -> JSONResponse:
        return JSONResponse(
            status_code=413,
            content={
                "error": "context_window_exceeded",
                "message": str(exc),
                "estimated_tokens": exc.estimate,
                "output_budget": exc.output_budget,
                "limit": exc.limit,
            },
        )

    @app.exception_handler(LLMValidationError)
    async def _invalid(_: Request, exc: LLMValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=502,
            content={"error": "invalid_model_output", "message": str(exc), "errors": exc.errors, "raw": exc.raw},
        )

    @app.exception_handler(ModelUnavailableError)
    async def _unavailable(_: Request, exc: ModelUnavailableError) -> JSONResponse:
        return JSONResponse(status_code=502, content={"error": "model_unavailable", "message": str(exc)})

    @app.exception_handler(FakeScriptExhausted)
    async def _fake_exhausted(_: Request, exc: FakeScriptExhausted) -> JSONResponse:
        # LLM_PROVIDER=fake in a running service: there is no model to answer.
        return JSONResponse(
            status_code=502,
            content={
                "error": "model_unavailable",
                "message": "No model is configured: LLM_PROVIDER=fake has no scripted answers. "
                "Set LLM_PROVIDER=vllm with VLLM_BASE_URL and VLLM_MODEL for real proposals.",
            },
        )

    @app.exception_handler(TemplateError)
    async def _template(_: Request, exc: TemplateError) -> JSONResponse:
        return JSONResponse(status_code=500, content={"error": "prompt_template", "message": str(exc)})
