"""FastAPI application factory.

Run with:  uvicorn spec2backlog.main:create_app --factory
Configuration is validated when the app is created, so a bad setting stops startup.
"""

from __future__ import annotations

from fastapi import FastAPI, Request
from pydantic import BaseModel

from spec2backlog import __doc__ as _pkg_doc
from spec2backlog.api.jira import install_jira_error_handlers
from spec2backlog.api.jira import router as jira_router
from spec2backlog.api.propose import install_error_handlers
from spec2backlog.api.propose import router as propose_router
from spec2backlog.config import Settings, load_settings
from spec2backlog.jira.runner import JiraRunService
from spec2backlog.llm import LLMClient, create_llm_client
from spec2backlog.proposal.service import ProposalService
from spec2backlog.proposal.templates import FileTemplateSource, TemplateSource
from spec2backlog.storage.runs import RunStore


class HealthResponse(BaseModel):
    status: str
    llm_provider: str
    model: str | None
    jira_flavor: str | None


def create_app(
    settings: Settings | None = None,
    llm_client: LLMClient | None = None,
    templates: TemplateSource | None = None,
    jira_runs: JiraRunService | None = None,
) -> FastAPI:
    settings = settings or load_settings()
    app = FastAPI(title="Spec-to-Backlog", description=_pkg_doc or "")
    app.state.settings = settings
    app.state.proposals = ProposalService(
        llm_client or create_llm_client(settings), settings, templates or FileTemplateSource()
    )
    if jira_runs is None:
        store = RunStore(settings.database_path)
        store.reset_running()  # runs interrupted by a previous process become resumable
        jira_runs = JiraRunService(settings, store)
    app.state.jira_runs = jira_runs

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
    install_error_handlers(app)
    install_jira_error_handlers(app)
    return app
