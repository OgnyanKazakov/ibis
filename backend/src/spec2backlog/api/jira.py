"""Jira endpoints: projects, dry-run plan, create runs and resume.

Status codes: 503 Jira not configured, 502 Jira error on a direct read,
404 unknown run or draft, 409 run already executing. A failed or partial run is
still a 200 with its status, because the run record is the result. With
``background`` the answer is 202 with the run as it stands, and the client
polls ``GET /api/jira/runs/{id}``.
"""

from __future__ import annotations

from fastapi import APIRouter, FastAPI, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from spec2backlog.jira.errors import JiraError, JiraNotConfiguredError
from spec2backlog.jira.plan import Plan
from spec2backlog.jira.runner import JiraRunService, RunBusyError, RunNotFoundError, RunView
from spec2backlog.schema import Backlog
from spec2backlog.storage.drafts import DraftNotFoundError, DraftStore

router = APIRouter(prefix="/api/jira", tags=["jira"])


class ProjectOut(BaseModel):
    key: str
    name: str


class BacklogRequest(BaseModel):
    backlog: Backlog


class StartRunRequest(BacklogRequest):
    draft_id: str | None = Field(None, description="The draft this backlog comes from; recorded on the run.")
    background: bool = Field(False, description="Answer 202 at once and execute after responding.")


class ResumeRequest(BaseModel):
    background: bool = False
    use_current_mapping: bool = Field(
        False, description="Re-pin the run to the active Jira mapping (e.g. after fixing it in Settings)."
    )


def _runs(request: Request) -> JiraRunService:
    return request.app.state.jira_runs  # type: ignore[no-any-return]


@router.get("/projects", response_model=list[ProjectOut])
async def list_projects(request: Request) -> list[ProjectOut]:
    return [ProjectOut(key=p.key, name=p.name) for p in await _runs(request).list_projects()]


@router.post("/plan", response_model=Plan)
def plan(body: BacklogRequest, request: Request) -> Plan:
    return _runs(request).plan(body.backlog)


@router.post("/runs", response_model=RunView)
async def start_run(body: StartRunRequest, request: Request, response: Response) -> RunView:
    if body.draft_id is not None:
        drafts: DraftStore = request.app.state.drafts
        if not drafts.exists(body.draft_id):
            raise DraftNotFoundError(body.draft_id)
    if body.background:
        response.status_code = 202
    return await _runs(request).start(body.backlog, draft_id=body.draft_id, background=body.background)


@router.get("/runs/{run_id}", response_model=RunView)
def get_run(run_id: str, request: Request) -> RunView:
    return _runs(request).get(run_id)


@router.post("/runs/{run_id}/resume", response_model=RunView)
async def resume_run(run_id: str, request: Request, response: Response, body: ResumeRequest | None = None) -> RunView:
    background = body.background if body else False
    view = await _runs(request).resume(
        run_id, background=background, use_current_mapping=body.use_current_mapping if body else False
    )
    if background:
        response.status_code = 202
    return view


def install_jira_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(JiraNotConfiguredError)
    async def _not_configured(_: Request, exc: JiraNotConfiguredError) -> JSONResponse:
        return JSONResponse(
            status_code=503, content={"error": "jira_not_configured", "message": str(exc), "missing": exc.missing}
        )

    @app.exception_handler(JiraError)
    async def _jira(_: Request, exc: JiraError) -> JSONResponse:
        return JSONResponse(status_code=502, content={"error": "jira_error", "message": str(exc)})

    @app.exception_handler(RunNotFoundError)
    async def _not_found(_: Request, exc: RunNotFoundError) -> JSONResponse:
        return JSONResponse(status_code=404, content={"error": "run_not_found", "message": f"No run {exc}"})

    @app.exception_handler(RunBusyError)
    async def _busy(_: Request, exc: RunBusyError) -> JSONResponse:
        return JSONResponse(status_code=409, content={"error": "run_busy", "message": str(exc)})
