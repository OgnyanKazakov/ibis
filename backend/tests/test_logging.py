"""Request IDs, request lines, formats and the JSON 500."""

import json
from pathlib import Path
from typing import Any

import pytest
import respx
from fastapi.testclient import TestClient

from conftest import FIXTURES
from jira_helpers import CLOUD_URL, TOKEN, FakeJira, cloud_settings
from spec2backlog.config import load_settings
from spec2backlog.llm import FakeLLMClient
from spec2backlog.main import create_app


def client(tmp_path: Path, **settings: Any) -> TestClient:
    return TestClient(create_app(load_settings(llm_provider="fake", database_path=tmp_path / "app.db", **settings), FakeLLMClient()))


def test_request_id_echoed_and_logged(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    api = client(tmp_path)
    capsys.readouterr()
    response = api.get("/api/health", headers={"X-Request-ID": "abc-123"})
    assert response.headers["X-Request-ID"] == "abc-123"
    lines = [line for line in capsys.readouterr().err.splitlines() if "http.request" in line]
    assert len(lines) == 1
    assert "rid=abc-123" in lines[0] and "method=GET path=/api/health status=200" in lines[0] and "duration_ms=" in lines[0]


@pytest.mark.parametrize("bad", ["has spaces", "x" * 65, "semi;colon"])
def test_invalid_request_id_replaced(tmp_path: Path, bad: str) -> None:
    rid = client(tmp_path).get("/api/health", headers={"X-Request-ID": bad}).headers["X-Request-ID"]
    assert rid != bad and len(rid) == 12


def test_generated_request_id_when_absent(tmp_path: Path) -> None:
    api = client(tmp_path)
    first, second = (api.get("/api/health").headers["X-Request-ID"] for _ in range(2))
    assert first != second


def test_json_format(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    api = client(tmp_path, log_format="json")
    capsys.readouterr()
    api.get("/api/health", headers={"X-Request-ID": "j-1"})
    records = [json.loads(line) for line in capsys.readouterr().err.splitlines() if line.strip()]
    request = next(r for r in records if r["message"] == "http.request")
    assert request["request_id"] == "j-1" and request["status"] == 200 and request["path"] == "/api/health"
    assert {"time", "level", "logger", "duration_ms"} <= set(request)


def test_ui_files_not_logged_at_info(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<!doctype html><title>ui</title>")
    api = client(tmp_path, frontend_dist_dir=dist)
    capsys.readouterr()
    api.get("/drafts/abc")
    api.get("/api/health")
    lines = [line for line in capsys.readouterr().err.splitlines() if "http.request" in line]
    assert len(lines) == 1 and "path=/api/health" in lines[0]


def test_log_level_debug_includes_ui_files(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<!doctype html><title>ui</title>")
    api = client(tmp_path, frontend_dist_dir=dist, log_level="DEBUG")
    capsys.readouterr()
    api.get("/drafts/abc")
    assert "path=/drafts/abc" in capsys.readouterr().err


def test_configure_is_idempotent(tmp_path: Path) -> None:
    import logging

    client(tmp_path)
    client(tmp_path)
    handlers = [h for h in logging.getLogger("spec2backlog").handlers if h.get_name() == "spec2backlog-handler"]
    assert len(handlers) == 1


# --- Events, the JSON 500, and nothing sensitive -------------------------------------

SAMPLE_JSON: dict[str, Any] = json.loads((FIXTURES / "sample_backlog.json").read_text())
RESPONSES: list[dict[str, Any]] = json.loads((FIXTURES / "sample_fake_responses.json").read_text())


def jira_client(tmp_path: Path, llm: FakeLLMClient | None = None) -> TestClient:
    settings = cloud_settings(database_path=tmp_path / "app.db")
    return TestClient(create_app(settings, llm or FakeLLMClient()))


def err_lines(capsys: pytest.CaptureFixture[str]) -> list[str]:
    return capsys.readouterr().err.splitlines()


@respx.mock
def test_run_events(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    FakeJira(respx.mock, CLOUD_URL)
    with jira_client(tmp_path) as api:
        capsys.readouterr()
        run = api.post("/api/jira/runs", json={"backlog": SAMPLE_JSON}, headers={"X-Request-ID": "run-1"}).json()
        lines = err_lines(capsys)
    starts = [line for line in lines if " run.start " in line]
    created = [line for line in lines if " run.item created " in line]
    ends = [line for line in lines if " run.end " in line]
    assert len(starts) == 1 and f"run={run['id']}" in starts[0] and "items=16" in starts[0]
    assert len(created) == 16 and all("rid=run-1" in line for line in created)
    assert "local_id=E1 kind=epic key=EXP-1" in created[0]
    assert len(ends) == 1 and "status=completed" in ends[0]


@respx.mock
def test_background_run_lines_keep_the_starting_request_id(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    import time

    FakeJira(respx.mock, CLOUD_URL)
    with jira_client(tmp_path) as api:
        capsys.readouterr()
        run = api.post("/api/jira/runs", json={"backlog": SAMPLE_JSON, "background": True}, headers={"X-Request-ID": "bg-1"}).json()
        for _ in range(500):
            if api.get(f"/api/jira/runs/{run['id']}", headers={"X-Request-ID": "poll"}).json()["status"] == "completed":
                break
            time.sleep(0.01)
        lines = err_lines(capsys)
    created = [line for line in lines if " run.item created " in line]
    assert len(created) == 16 and all("rid=bg-1" in line for line in created)


def test_unexpected_error_is_json_500_with_reference(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    app = create_app(load_settings(llm_provider="fake", database_path=tmp_path / "app.db"), FakeLLMClient())

    @app.get("/api/boom")
    def boom() -> None:
        raise RuntimeError("secret detail")

    api = TestClient(app)
    capsys.readouterr()
    response = api.get("/api/boom", headers={"X-Request-ID": "r-42"})
    assert response.status_code == 500
    assert response.json() == {"error": "internal_error", "message": "Unexpected server error", "request_id": "r-42"}
    assert "secret detail" not in response.text and response.headers["X-Request-ID"] == "r-42"
    log = capsys.readouterr().err
    assert "http.unhandled_error rid=r-42" in log and "RuntimeError: secret detail" in log  # traceback in the log only
    assert "path=/api/boom status=500" in log


@respx.mock
def test_full_flow_logs_no_content_or_secrets(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    FakeJira(respx.mock, CLOUD_URL)
    llm = FakeLLMClient(RESPONSES)
    spec = (FIXTURES / "sample_prd.md").read_text() + "\nPRD-MARKER-123\n"
    with jira_client(tmp_path, llm) as api:
        capsys.readouterr()
        draft = api.post("/api/drafts", json={"spec_text": spec, "project_key": "EXP"}).json()
        epics = api.post("/api/propose/epics", json={"spec_text": spec, "project_key": "EXP", "draft_id": draft["id"]}).json()
        backlog = {"project_key": "EXP", "epics": [e | {"tickets": []} for e in epics["epics"]], "open_questions": epics["open_questions"]}
        tickets = api.post("/api/propose/tickets", json={"spec_text": spec, "backlog": backlog, "draft_id": draft["id"]}).json()
        api.post("/api/jira/plan", json={"backlog": tickets["backlog"]})
        run = api.post("/api/jira/runs", json={"backlog": tickets["backlog"], "draft_id": draft["id"]}).json()
        assert run["status"] == "completed"
        settings = api.get("/api/settings/rules").json()
        api.put("/api/settings/rules", json={"base_version": settings["version"], "author": "Dana", "content": settings["content"] + "\nRULE-MARKER-9\n"})
        log = capsys.readouterr().err

    assert "proposal" in log and "run.end" in log and "settings.saved" in log and "draft.created" in log
    forbidden = ["PRD-MARKER-123", TOKEN, "RULE-MARKER-9", "{{rules}}"]
    for epic in tickets["backlog"]["epics"]:
        forbidden.append(epic["goal"])
        for ticket in epic["tickets"]:
            forbidden.append(ticket["description"])
            forbidden.extend(ticket["acceptance_criteria"])
    leaked = [text for text in forbidden if text and text in log]
    assert leaked == []
