"""Background runs (202 + polling), the draft link, and the runs table migration."""

import json
import sqlite3
import time
from pathlib import Path
from typing import Any

import pytest
import respx
from fastapi.testclient import TestClient

from conftest import FIXTURES
from jira_helpers import CLOUD_URL, FakeJira, cloud_settings
from spec2backlog.config import Settings
from spec2backlog.jira.client import JiraClient
from spec2backlog.jira.runner import JiraRunService, RunBusyError
from spec2backlog.llm import FakeLLMClient
from spec2backlog.main import create_app
from spec2backlog.schema import Backlog
from spec2backlog.storage.drafts import DraftStore
from spec2backlog.storage.runs import RunStore

SAMPLE_JSON: dict[str, Any] = json.loads((FIXTURES / "sample_backlog.json").read_text())
SAMPLE = Backlog.model_validate(SAMPLE_JSON)
N_ITEMS = 16


async def no_sleep(_: float) -> None:
    return None


def service(settings: Settings, db: Path) -> JiraRunService:
    return JiraRunService(settings, RunStore(db), lambda: JiraClient(settings, sleep=no_sleep))


def app(tmp_path: Path) -> TestClient:
    settings = cloud_settings(database_path=tmp_path / "app.db")
    db = tmp_path / "app.db"
    return TestClient(create_app(settings, FakeLLMClient(), jira_runs=service(settings, db), drafts=DraftStore(db)))


def poll(api: TestClient, run_id: str, timeout: float = 5.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while True:
        run: dict[str, Any] = api.get(f"/api/jira/runs/{run_id}").json()
        if run["status"] not in ("pending", "running") or time.monotonic() > deadline:
            return run
        time.sleep(0.01)


# --- Service level -------------------------------------------------------------


@respx.mock
async def test_background_progress_busy_then_completed(tmp_path: Path) -> None:
    fake = FakeJira(respx.mock, CLOUD_URL, pause_before=5)  # hold the 5th write
    svc = service(cloud_settings(), tmp_path / "app.db")

    started = await svc.start(SAMPLE, background=True)
    assert started.status == "pending" and started.counts == {"planned": N_ITEMS}

    await fake.paused.wait()
    mid = svc.get(started.id)
    assert mid.status == "running"
    assert mid.counts == {"created": 4, "in_progress": 1, "planned": N_ITEMS - 5}
    with pytest.raises(RunBusyError):
        await svc.resume(started.id, background=True)

    fake.release.set()
    await svc.wait_idle()
    assert svc.get(started.id).status == "completed"
    assert len(fake.issues) == 11 and len(fake.links) == 5


@respx.mock
async def test_background_resume_after_failure(tmp_path: Path) -> None:
    FakeJira(respx.mock, CLOUD_URL, fail_on={5: 400})
    svc = service(cloud_settings(), tmp_path / "app.db")
    first = await svc.start(SAMPLE)
    assert first.status == "partial"
    resumed = await svc.resume(first.id, background=True)
    assert resumed.status == "partial"  # unchanged until the task runs
    await svc.wait_idle()
    assert svc.get(first.id).status == "completed"


# --- HTTP ------------------------------------------------------------------------


@respx.mock
def test_http_background_start_polled_to_completed(tmp_path: Path) -> None:
    FakeJira(respx.mock, CLOUD_URL)
    with app(tmp_path) as api:
        response = api.post("/api/jira/runs", json={"backlog": SAMPLE_JSON, "background": True})
        assert response.status_code == 202
        assert response.json()["status"] in ("pending", "running")
        final = poll(api, response.json()["id"])
        assert final["status"] == "completed" and final["counts"] == {"created": N_ITEMS}


@respx.mock
def test_http_background_resume_is_202(tmp_path: Path) -> None:
    FakeJira(respx.mock, CLOUD_URL, fail_on={5: 400})
    with app(tmp_path) as api:
        run = api.post("/api/jira/runs", json={"backlog": SAMPLE_JSON}).json()
        assert run["status"] == "partial"
        response = api.post(f"/api/jira/runs/{run['id']}/resume", json={"background": True})
        assert response.status_code == 202
        assert poll(api, run["id"])["status"] == "completed"
        # A resume without a body still blocks, as before.
        assert api.post(f"/api/jira/runs/{run['id']}/resume").status_code == 200


@respx.mock
def test_unknown_draft_is_404_before_any_jira_call(tmp_path: Path) -> None:
    with app(tmp_path) as api:
        response = api.post("/api/jira/runs", json={"backlog": SAMPLE_JSON, "draft_id": "nope"})
        assert response.status_code == 404 and response.json()["error"] == "draft_not_found"
    assert len(respx.mock.calls) == 0


@respx.mock
def test_draft_lists_its_runs(tmp_path: Path) -> None:
    FakeJira(respx.mock, CLOUD_URL)
    with app(tmp_path) as api:
        draft = api.post("/api/drafts", json={"spec_text": "# S", "project_key": "EXP"}).json()
        first = api.post("/api/jira/runs", json={"backlog": SAMPLE_JSON, "draft_id": draft["id"]}).json()
        second = api.post(
            "/api/jira/runs", json={"backlog": SAMPLE_JSON, "draft_id": draft["id"], "background": True}
        ).json()
        poll(api, second["id"])
        assert first["draft_id"] == draft["id"]
        runs = api.get(f"/api/drafts/{draft['id']}").json()["runs"]
        assert [(r["id"], r["status"]) for r in runs] == [(second["id"], "completed"), (first["id"], "completed")]


# --- Migration -------------------------------------------------------------------

M3_SCHEMA = """
CREATE TABLE runs (id TEXT PRIMARY KEY, label TEXT NOT NULL UNIQUE, project_key TEXT NOT NULL,
    flavor TEXT NOT NULL, backlog_json TEXT NOT NULL, status TEXT NOT NULL, error TEXT,
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE run_items (run_id TEXT NOT NULL REFERENCES runs(id), ordinal INTEGER NOT NULL,
    local_id TEXT NOT NULL, kind TEXT NOT NULL, state TEXT NOT NULL, jira_key TEXT, error TEXT,
    PRIMARY KEY (run_id, ordinal));
INSERT INTO runs VALUES ('old', 's2b-0000beef', 'EXP', 'cloud', '{}', 'completed', NULL,
    '2026-11-30T10:00:00+00:00', '2026-11-30T10:00:00+00:00');
INSERT INTO run_items VALUES ('old', 1, 'E1', 'epic', 'created', 'EXP-1', NULL);
"""


def test_milestone3_database_gains_draft_id(tmp_path: Path) -> None:
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as conn:
        conn.executescript(M3_SCHEMA)
    store = RunStore(path)
    old = store.get_run("old")
    assert old is not None and old.draft_id is None and old.items[0].jira_key == "EXP-1"
    with sqlite3.connect(path) as conn:
        columns = {row[1] for row in conn.execute("PRAGMA table_info(runs)")}
    assert "draft_id" in columns
    DraftStore(path)  # opening again is idempotent
    RunStore(path)
