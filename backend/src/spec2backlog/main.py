"""FastAPI application factory.

Run with:  uvicorn spec2backlog.main:create_app --factory
Configuration is validated when the app is created, so a bad setting stops startup.
With FRONTEND_DIST_DIR set, the same process also serves the built UI.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Awaitable, Callable
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel

from spec2backlog import __doc__ as _pkg_doc
from spec2backlog.api.drafts import install_draft_error_handlers
from spec2backlog.api.drafts import router as drafts_router
from spec2backlog.api.jira import install_jira_error_handlers
from spec2backlog.api.jira import router as jira_router
from spec2backlog.api.propose import install_error_handlers
from spec2backlog.api.settings import install_settings_error_handlers
from spec2backlog.api.settings import router as settings_router
from spec2backlog.api.propose import router as propose_router
from spec2backlog.config import Settings, load_settings
from spec2backlog.logging_setup import configure as configure_logging
from spec2backlog.logging_setup import log_event, request_id_from, request_id_var
from spec2backlog.jira.runner import JiraRunService, MappingSource
from spec2backlog.llm import LLMClient, create_llm_client
from spec2backlog.proposal.service import ProposalService
from spec2backlog.proposal.templates import TemplateSource
from spec2backlog.storage.drafts import DraftStore
from spec2backlog.storage.proposals import ProposalLog
from spec2backlog.storage.runs import RunStore
from spec2backlog.versions.seed import seed_config, warn_about_drift
from spec2backlog.versions.source import StoredTemplateSource
from spec2backlog.versions.mapping import JiraMapping
from spec2backlog.versions.store import ConfigStore


log = logging.getLogger("spec2backlog.http")


class HealthResponse(BaseModel):
    status: str
    llm_provider: str
    model: str | None
    jira_flavor: str | None


def active_mapping(config: ConfigStore) -> MappingSource:
    """The active Jira mapping version from Settings, read fresh for every plan or run."""

    def source() -> tuple[int | None, JiraMapping]:
        active = config.require_active("jira_mapping")
        return active.version, JiraMapping.model_validate(active.content)

    return source


def create_app(
    settings: Settings | None = None,
    llm_client: LLMClient | None = None,
    templates: TemplateSource | None = None,
    jira_runs: JiraRunService | None = None,
    drafts: DraftStore | None = None,
    config: ConfigStore | None = None,
) -> FastAPI:
    settings = settings or load_settings()
    configure_logging(settings)
    if config is None:
        config = ConfigStore(settings.database_path)
        seed_config(config, settings)  # version 1 of each document, from prompts/, rules/ and .env
        warn_about_drift(config, settings)
    app = FastAPI(title="Spec-to-Backlog", description=_pkg_doc or "")
    app.middleware("http")(_request_context)
    app.state.settings = settings
    app.state.config = config
    app.state.proposals = ProposalService(
        llm_client or create_llm_client(settings), settings, templates or StoredTemplateSource(config)
    )
    if jira_runs is None:
        store = RunStore(settings.database_path)
        store.reset_running()  # runs interrupted by a previous process become resumable
        jira_runs = JiraRunService(settings, store, mapping_source=active_mapping(config))
    app.state.jira_runs = jira_runs
    app.state.drafts = drafts or DraftStore(settings.database_path)
    app.state.proposal_log = ProposalLog(app.state.drafts.path)  # same file, so drafts can list them

    @app.get("/api/health", response_model=HealthResponse)
    def health(request: Request) -> HealthResponse:
        # Purely local: never contacts vLLM or Jira, and exposes no secrets.
        s: Settings = request.app.state.settings
        return HealthResponse(
            status="ok",
            llm_provider=s.llm_provider.value,
            model=s.vllm_model,
            jira_flavor=s.jira_flavor.value if s.jira_flavor else None,
        )

    app.include_router(propose_router)
    app.include_router(jira_router)
    app.include_router(drafts_router)
    app.include_router(settings_router)
    install_error_handlers(app)
    install_jira_error_handlers(app)
    install_draft_error_handlers(app)
    install_settings_error_handlers(app)
    if settings.frontend_dist_dir is not None:
        _serve_ui(app, settings.frontend_dist_dir)
    return app


async def _request_context(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    """Request ID, one log line per request, and a JSON 500 for anything unexpected."""
    request_id = request_id_from(request.headers.get("x-request-id"))
    token = request_id_var.set(request_id)
    started = time.perf_counter()
    try:
        try:
            response = await call_next(request)
        except Exception:
            log.exception("http.unhandled_error")
            response = JSONResponse(
                status_code=500,
                content={"error": "internal_error", "message": "Unexpected server error", "request_id": request_id},
            )
        response.headers["X-Request-ID"] = request_id
        level = logging.INFO if request.url.path.startswith("/api") else logging.DEBUG
        log_event(
            log,
            "http.request",
            level,
            method=request.method,
            path=request.url.path,
            status=response.status_code,
            duration_ms=round((time.perf_counter() - started) * 1000, 1),
        )
        return response
    finally:
        request_id_var.reset(token)


def _serve_ui(app: FastAPI, dist: Path) -> None:
    """Serve the built UI, falling back to index.html for client-side routes.

    Registered after every API router, so it only sees paths nothing else
    matched. Unknown /api paths keep a JSON 404 instead of getting the UI.
    """
    root = dist.resolve()
    index = root / "index.html"

    @app.api_route("/api/{rest:path}", methods=["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
    def api_not_found(rest: str) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": "Not Found"})

    @app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    def ui(path: str) -> Response:
        candidate = (root / path).resolve()
        if path and candidate.is_file() and candidate.is_relative_to(root):
            return FileResponse(candidate)
        return FileResponse(index)
