"""Proposal endpoints. Stateless: the TL's edited draft travels in the request body.

Status codes: 422 invalid input, 413 prompt exceeds the context window,
502 the model failed (pass 1), 200 with ``failures`` for partial pass-2 results.
"""

from __future__ import annotations

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from spec2backlog.llm import LLMValidationError, ModelUnavailableError
from spec2backlog.llm.fake import FakeScriptExhausted
from spec2backlog.proposal.budget import ContextBudgetError
from spec2backlog.proposal.service import EpicsProposal, ProposalInputError, ProposalService, TicketsProposal
from spec2backlog.proposal.templates import TemplateError
from spec2backlog.schema import Backlog

router = APIRouter(prefix="/api/propose", tags=["propose"])


class EpicsRequest(BaseModel):
    spec_text: str = Field(description="The pasted PRD, markdown or plain text.")
    project_key: str = Field(description="Target Jira project key.")
    extra_instructions: str | None = Field(None, description='Optional guidance, e.g. "mobile only".')


class TicketsRequest(BaseModel):
    spec_text: str
    backlog: Backlog = Field(description="The draft after the TL's edits; epics may already hold tickets.")
    extra_instructions: str | None = None
    epic_ids: list[str] | None = Field(None, description="Only (re)generate these epics; default all.")


def _service(request: Request) -> ProposalService:
    return request.app.state.proposals  # type: ignore[no-any-return]


@router.post("/epics", response_model=EpicsProposal)
async def propose_epics(body: EpicsRequest, request: Request) -> EpicsProposal:
    return await _service(request).propose_epics(
        spec_text=body.spec_text, project_key=body.project_key, extra_instructions=body.extra_instructions
    )


@router.post("/tickets", response_model=TicketsProposal)
async def propose_tickets(body: TicketsRequest, request: Request) -> TicketsProposal:
    return await _service(request).propose_tickets(
        spec_text=body.spec_text,
        backlog=body.backlog,
        extra_instructions=body.extra_instructions,
        epic_ids=body.epic_ids,
    )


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
