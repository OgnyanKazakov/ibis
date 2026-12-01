import json
from pathlib import Path
from typing import Any

import respx
from fastapi.testclient import TestClient

from conftest import FIXTURES
from jira_helpers import CLOUD_URL, FakeJira, cloud_settings
from spec2backlog.config import Settings, load_settings
from spec2backlog.jira.client import JiraClient
from spec2backlog.jira.runner import JiraRunService
from spec2backlog.llm import FakeLLMClient
from spec2backlog.main import create_app
from spec2backlog.storage.runs import RunStore

SAMPLE: dict[str, Any] = json.loads((FIXTURES / "sample_backlog.json").read_text())


async def no_sleep(_: float) -> None:
    return None


def api(settings: Settings, tmp_path: Path) -> TestClient:
    runs = JiraRunService(settings, RunStore(tmp_path / "runs.db"), lambda: JiraClient(settings, sleep=no_sleep))
    return TestClient(create_app(settings, FakeLLMClient(), jira_runs=runs))


@respx.mock
def test_start_run_happy_path(tmp_path: Path) -> None:
    FakeJira(respx.mock, CLOUD_URL)
    response = api(cloud_settings(), tmp_path).post("/api/jira/runs", json={"backlog": SAMPLE})
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "completed" and body["label"].startswith("s2b-")
    issues = [i for i in body["items"] if i["kind"] != "link"]
    assert all(i["key"] and i["url"].startswith(f"{CLOUD_URL}/browse/") for i in issues)


@respx.mock
def test_partial_run_returns_200_then_get_and_resume(tmp_path: Path) -> None:
    FakeJira(respx.mock, CLOUD_URL, fail_on={5: 400})
    client = api(cloud_settings(), tmp_path)
    first = client.post("/api/jira/runs", json={"backlog": SAMPLE})
    assert first.status_code == 200 and first.json()["status"] == "partial"
    run_id = first.json()["id"]
    assert client.get(f"/api/jira/runs/{run_id}").json()["status"] == "partial"
    resumed = client.post(f"/api/jira/runs/{run_id}/resume")
    assert resumed.status_code == 200 and resumed.json()["status"] == "completed"


def test_jira_not_configured_is_503(tmp_path: Path) -> None:
    client = api(load_settings(llm_provider="fake"), tmp_path)
    for method, path, body in [
        ("get", "/api/jira/projects", None),
        ("post", "/api/jira/runs", {"backlog": SAMPLE}),
    ]:
        response = client.request(method, path, json=body)
        assert response.status_code == 503
        assert "JIRA_FLAVOR" in response.json()["missing"]


def test_plan_offline_and_unknown_run(tmp_path: Path) -> None:
    client = api(cloud_settings(), tmp_path)
    plan = client.post("/api/jira/plan", json={"backlog": SAMPLE})
    assert plan.status_code == 200
    assert [s["kind"] for s in plan.json()["steps"]][:3] == ["epic"] * 3
    assert plan.json()["steps"][3]["body"]["fields"]["parent"] == {"key": "${E1}"}
    assert client.post("/api/jira/runs/nope/resume").status_code == 404
    assert client.get("/api/jira/runs/nope").status_code == 404


@respx.mock
def test_projects_listed(tmp_path: Path) -> None:
    FakeJira(respx.mock, CLOUD_URL)
    assert api(cloud_settings(), tmp_path).get("/api/jira/projects").json() == [{"key": "EXP", "name": "Expenses"}]


def test_default_app_uses_database_path(tmp_path: Path) -> None:
    settings = cloud_settings(database_path=tmp_path / "x" / "runs.db")
    TestClient(create_app(settings, FakeLLMClient()))
    assert (tmp_path / "x" / "runs.db").exists()
