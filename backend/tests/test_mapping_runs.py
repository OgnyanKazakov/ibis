"""The Jira mapping from Settings in plans and runs, and how runs pin it."""

import json
from pathlib import Path
from typing import Any

import respx
from fastapi.testclient import TestClient

from conftest import FIXTURES
from jira_helpers import CLOUD_URL, FakeJira, cloud_settings
from spec2backlog.config import Settings
from spec2backlog.jira.client import JiraClient
from spec2backlog.jira.plan import RUN_LABEL, build_plan
from spec2backlog.jira.runner import JiraRunService
from spec2backlog.llm import FakeLLMClient
from spec2backlog.main import active_mapping, create_app
from spec2backlog.schema import Backlog
from spec2backlog.storage.runs import ItemRecord, RunStore
from spec2backlog.versions.seed import seed_config
from spec2backlog.versions.store import ConfigStore

SAMPLE_JSON: dict[str, Any] = json.loads((FIXTURES / "sample_backlog.json").read_text())
SAMPLE = Backlog.model_validate(SAMPLE_JSON)


async def no_sleep(_: float) -> None:
    return None


def save_mapping(config: ConfigStore, author: str = "Dana", **changes: Any) -> int:
    active = config.require_active("jira_mapping")
    content = json.loads(json.dumps(active.content))
    for key, value in changes.items():
        if key in ("Spike", "Story", "Task", "Epic", "Bug"):
            content["issue_types"][key] = value
        else:
            content[key] = value
    return config.save("jira_mapping", base_version=active.version, author=author, content=content).version


def service(settings: Settings, tmp_path: Path) -> tuple[JiraRunService, ConfigStore]:
    db = tmp_path / "app.db"
    config = ConfigStore(db)
    seed_config(config, settings)
    runs = JiraRunService(settings, RunStore(db), lambda: JiraClient(settings, sleep=no_sleep), active_mapping(config))
    return runs, config


def fields_of(fake: FakeJira, summary: str) -> dict[str, Any]:
    return next(body["fields"] for path, body in fake.create_calls if path.endswith("/issue") and body["fields"]["summary"] == summary)


# --- Plans use the active mapping ---------------------------------------------------


def test_saved_mapping_drives_the_plan_over_http(tmp_path: Path) -> None:
    settings = cloud_settings(database_path=tmp_path / "app.db")
    api = TestClient(create_app(settings, FakeLLMClient()))
    mapping = api.get("/api/settings/jira_mapping").json()
    content = mapping["content"]
    content["issue_types"]["Spike"] = "Task"
    content["default_labels"] = ["spec2backlog", "mobile"]
    saved = api.put("/api/settings/jira_mapping", json={"base_version": 1, "author": "Dana", "content": content})
    assert saved.status_code == 201

    plan = api.post("/api/jira/plan", json={"backlog": SAMPLE_JSON}).json()
    assert plan["mapping_version"] == 2
    spike = next(s for s in plan["steps"] if s["local_id"] == "E2-T1")
    assert spike["body"]["fields"]["issuetype"] == {"name": "Task"}
    e1t1 = next(s for s in plan["steps"] if s["local_id"] == "E1-T1")
    assert e1t1["body"]["fields"]["labels"] == ["mobile", "spec2backlog", RUN_LABEL]  # no duplicate "mobile"
    for step in (s for s in plan["steps"] if s["kind"] != "link"):  # every issue gets the defaults and the run label
        labels = step["body"]["fields"]["labels"]
        assert "spec2backlog" in labels and "mobile" in labels and labels[-1] == RUN_LABEL


def test_story_points_and_link_type_from_mapping(tmp_path: Path) -> None:
    runs, config = service(cloud_settings(), tmp_path)
    save_mapping(config, story_points_field="customfield_10016", link_type="Depends")
    plan = runs.plan(SAMPLE)
    e1t1 = next(s for s in plan.steps if s.local_id == "E1-T1")
    assert e1t1.body["fields"]["customfield_10016"] == 5
    assert {s.body["type"]["name"] for s in plan.steps if s.kind == "link"} == {"Depends"}


# --- Runs pin their mapping ---------------------------------------------------------


@respx.mock
async def test_mapping_edited_mid_run_does_not_change_the_rest(tmp_path: Path) -> None:
    fake = FakeJira(respx.mock, CLOUD_URL, fail_on={5: 400})  # 3 epics + 1 ticket created, then a failure
    runs, config = service(cloud_settings(), tmp_path)
    first = await runs.start(SAMPLE)
    assert first.status == "partial" and first.mapping_version == 1

    save_mapping(config, Spike="Task", default_labels=["late-label"])  # an architect edits Settings meanwhile
    resumed = await runs.resume(first.id)
    assert resumed.status == "completed" and resumed.mapping_version == 1
    spike = fields_of(fake, "Evaluate OCR providers for receipt extraction")
    assert spike["issuetype"] == {"name": "Spike"}
    assert all("late-label" not in body.get("fields", {}).get("labels", []) for _, body in fake.create_calls)


@respx.mock
async def test_fix_mapping_after_failed_preflight_then_resume(tmp_path: Path) -> None:
    fake = FakeJira(respx.mock, CLOUD_URL, issue_types=("Epic", "Story", "Task", "Sub-task"))
    runs, config = service(cloud_settings(), tmp_path)
    first = await runs.start(SAMPLE)
    assert first.status == "failed_preflight" and "Settings → Jira mapping → Spike" in (first.error or "")

    version = save_mapping(config, Spike="Task")
    resumed = await runs.resume(first.id)
    assert resumed.status == "completed" and resumed.mapping_version == version == 2
    assert fields_of(fake, "Evaluate OCR providers for receipt extraction")["issuetype"] == {"name": "Task"}


@respx.mock
async def test_legacy_run_without_snapshot_resumes(tmp_path: Path) -> None:
    FakeJira(respx.mock, CLOUD_URL)
    runs, _ = service(cloud_settings(), tmp_path)
    plan = build_plan(SAMPLE, cloud_settings())
    runs.store.create_run(  # as written by milestone 3/4a: no mapping columns
        run_id="legacy",
        label="s2b-0000aaaa",
        project_key="EXP",
        flavor="cloud",
        backlog_json=SAMPLE.model_dump_json(),
        items=[ItemRecord(s.ordinal, s.local_id, s.kind, "planned") for s in plan.steps],
    )
    resumed = await runs.resume("legacy")
    assert resumed.status == "completed" and resumed.mapping_version == 1


@respx.mock
async def test_resume_with_current_mapping_after_a_mapping_failure(tmp_path: Path) -> None:
    fake = FakeJira(respx.mock, CLOUD_URL, reject_fields={"customfield_99999"})  # not on the create screen
    runs, config = service(cloud_settings(), tmp_path)
    save_mapping(config, story_points_field="customfield_99999")  # v2: the wrong field
    first = await runs.start(SAMPLE)
    assert first.status == "partial" and first.mapping_versions == [2]
    assert "customfield_99999" in (first.error or "")

    fixed = save_mapping(config, story_points_field="customfield_10016")  # v3: corrected in Settings
    pinned = await runs.resume(first.id)  # the default keeps v2, so it fails the same way
    assert pinned.status == "partial"
    assert (pinned.mapping_version, pinned.active_mapping_version) == (2, 3)

    view = await runs.resume(first.id, use_current_mapping=True)
    assert view.status == "completed"
    assert (view.mapping_version, view.mapping_versions, view.active_mapping_version) == (fixed, [2, 3], 3)
    last_ticket = fields_of(fake, "Show receipt thumbnails in the approval list")
    assert last_ticket["customfield_10016"] == 3 and "customfield_99999" not in last_ticket
    assert len(fake.issues) == 11  # no duplicates: the 3 epics from the first attempt were kept


@respx.mock
def test_resume_use_current_mapping_over_http(tmp_path: Path) -> None:
    FakeJira(respx.mock, CLOUD_URL, reject_fields={"customfield_99999"})
    settings = cloud_settings(database_path=tmp_path / "app.db", jira_story_points_field="customfield_99999")
    db = tmp_path / "app.db"
    config = ConfigStore(db)
    seed_config(config, settings)
    runs = JiraRunService(settings, RunStore(db), lambda: JiraClient(settings, sleep=no_sleep), active_mapping(config))
    with TestClient(create_app(settings, FakeLLMClient(), jira_runs=runs, config=config)) as api:
        run = api.post("/api/jira/runs", json={"backlog": SAMPLE_JSON}).json()
        assert run["status"] == "partial" and run["mapping_versions"] == [1]
        save_mapping(config, story_points_field="")
        resumed = api.post(f"/api/jira/runs/{run['id']}/resume", json={"use_current_mapping": True}).json()
        assert resumed["status"] == "completed" and resumed["mapping_versions"] == [1, 2]
