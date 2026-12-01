"""Jira endpoints: projects, dry-run plan, create runs and resume.

Status codes: 503 Jira not configured, 502 Jira error on a direct read,
404 unknown run, 409 run already executing. A failed or partial run is still a
200 with its status, because the run record is the result.
"""

from __future__ import annotations

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from spec2backlog.jira.errors import JiraError, JiraNotConfiguredError
from spec2backlog.jira.plan import Plan
from spec2backlog.jira.runner import JiraRunService, RunBusyError, RunNotFoundError, RunView
from spec2backlog.schema import Backlog

router = APIRouter(prefix="/api/jira", tags=["jira"])


class ProjectOut(BaseModel):
    key: str
    name: str


class BacklogRequest(BaseModel):
    backlog: Backlog


def _runs(request: Request) -> JiraRunService:
    return request.app.state.jira_runs  # type: ignore[no-any-return]


@router.get("/projects", response_model=list[ProjectOut])
async def list_projects(request: Request) -> list[ProjectOut]:
    return [ProjectOut(key=p.key, name=p.name) for p in await _runs(request).list_projects()]


@router.post("/plan", response_model=Plan)
def plan(body: BacklogRequest, request: Request) -> Plan:
    return _runs(request).plan(body.backlog)


@router.post("/runs", response_model=RunView)
async def start_run(body: BacklogRequest, request: Request) -> RunView:
    return await _runs(request).start(body.backlog)


@router.get("/runs/{run_id}", response_model=RunView)
def get_run(run_id: str, request: Request) -> RunView:
    return _runs(request).get(run_id)


@router.post("/runs/{run_id}/resume", response_model=RunView)
async def resume_run(run_id: str, request: Request) -> RunView:
    return await _runs(request).resume(run_id)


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
