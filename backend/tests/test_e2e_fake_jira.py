"""The fake Jira HTTP server, driven by the app's real JiraClient over real HTTP."""

import json
from pathlib import Path
from typing import Any

import httpx

from conftest import FIXTURES
from e2e.fake_jira_server import create_fake_jira
from e2e.servers import serve
from spec2backlog.config import load_settings
from spec2backlog.jira.client import JiraClient
from spec2backlog.jira.runner import JiraRunService
from spec2backlog.schema import Backlog
from spec2backlog.storage.runs import RunStore

SAMPLE: dict[str, Any] = json.loads((FIXTURES / "sample_backlog.json").read_text())


def settings_for(url: str, tmp_path: Path):  # type: ignore[no-untyped-def]
    return load_settings(
        llm_provider="fake", jira_flavor="cloud", jira_base_url=url, jira_email="e2e@example.test",
        jira_api_token="e2e-token", database_path=tmp_path / "app.db",
    )


def backlog() -> Backlog:
    data = json.loads(json.dumps(SAMPLE))
    data["project_key"] = "LM"
    return Backlog.model_validate(data)


async def test_projects_and_full_run_over_http(tmp_path: Path) -> None:
    with serve(create_fake_jira()) as jira:
        settings = settings_for(jira.url, tmp_path)
        async with JiraClient(settings) as client:
            assert [p.key for p in await client.list_projects()] == ["LM"]
        runs = JiraRunService(settings, RunStore(tmp_path / "app.db"))
        view = await runs.start(backlog())
        assert view.status == "completed" and view.counts == {"created": 16}
        state = httpx.get(f"{jira.url}/_control/state").json()
        assert len(state["issues"]) == 11 and len(state["links"]) == 5
        assert sorted(state["issues"])[0] == "LM-1001"


async def test_nth_write_fails_once_then_resume_and_label_search(tmp_path: Path) -> None:
    with serve(create_fake_jira()) as jira:
        httpx.post(f"{jira.url}/_control/fail", json={"5": 400})
        settings = settings_for(jira.url, tmp_path)
        runs = JiraRunService(settings, RunStore(tmp_path / "app.db"))
        first = await runs.start(backlog())
        assert first.status == "partial" and first.items[4].state == "failed"
        assert "Simulated failure (e2e)" in (first.error or "")
        done = await runs.resume(first.id)
        assert done.status == "completed"
        async with JiraClient(settings) as client:
            found = await client.search_by_label("LM", first.label)
        assert len(found) == 11  # every issue carries the run label, none twice
        httpx.post(f"{jira.url}/_control/reset")
        assert httpx.get(f"{jira.url}/_control/state").json() == {"issues": {}, "links": [], "writes": []}
