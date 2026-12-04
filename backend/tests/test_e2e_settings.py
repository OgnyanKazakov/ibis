"""End to end through Settings: edit rules and mapping over HTTP, propose (versions
recorded on the draft), plan and run against a mocked Jira, edit the mapping
mid-run, resume pinned, then resume with the current mapping."""

import json
from pathlib import Path
from typing import Any

import respx
from fastapi.testclient import TestClient

from conftest import FIXTURES
from jira_helpers import CLOUD_URL, FakeJira, cloud_settings
from spec2backlog.jira.client import JiraClient
from spec2backlog.jira.runner import JiraRunService
from spec2backlog.llm import FakeLLMClient
from spec2backlog.main import active_mapping, create_app
from spec2backlog.storage.runs import RunStore
from spec2backlog.versions.seed import seed_config
from spec2backlog.versions.store import ConfigStore

RESPONSES: list[dict[str, Any]] = json.loads((FIXTURES / "sample_fake_responses.json").read_text())


async def no_sleep(_: float) -> None:
    return None


def put(api: TestClient, document: str, content: Any, author: str = "Dana") -> dict[str, Any]:
    active = api.get(f"/api/settings/{document}").json()
    response = api.put(f"/api/settings/{document}", json={"base_version": active["version"], "author": author, "content": content})
    assert response.status_code == 201, response.text
    return response.json()  # type: ignore[no-any-return]


@respx.mock
def test_settings_drive_proposals_and_runs(tmp_path: Path) -> None:
    fake = FakeJira(respx.mock, CLOUD_URL, issue_types=("Epic", "Story", "Task", "Sub-task"), reject_fields={"customfield_99999"})
    settings = cloud_settings(database_path=tmp_path / "app.db", llm_provider="fake")
    db = tmp_path / "app.db"
    config = ConfigStore(db)
    seed_config(config, settings)
    llm = FakeLLMClient(RESPONSES)
    runs = JiraRunService(settings, RunStore(db), lambda: JiraClient(settings, sleep=no_sleep), active_mapping(config))
    with TestClient(create_app(settings, llm, jira_runs=runs, config=config)) as api:
        # 1. Architects edit Settings.
        rules = put(api, "rules", api.get("/api/settings/rules").json()["content"] + "\nStories are at most 5 points.\n")
        mapping = api.get("/api/settings/jira_mapping").json()["content"]
        mapping["issue_types"]["Spike"] = "Task"  # this project has no Spike type
        mapping["default_labels"] = ["spec2backlog"]
        mapping["story_points_field"] = "customfield_99999"  # a mistake Jira will reject
        put(api, "jira_mapping", mapping)

        # 2. The TL proposes on a draft; the new rules reach the model and the versions are recorded.
        draft = api.post("/api/drafts", json={"spec_text": "# PRD", "project_key": "EXP"}).json()
        epics = api.post("/api/propose/epics", json={"spec_text": "# PRD", "project_key": "EXP", "draft_id": draft["id"]}).json()
        assert "Stories are at most 5 points." in llm.calls[0].messages[0]["content"]
        backlog = {"project_key": "EXP", "epics": [e | {"tickets": []} for e in epics["epics"]], "open_questions": epics["open_questions"]}
        tickets = api.post("/api/propose/tickets", json={"spec_text": "# PRD", "backlog": backlog, "draft_id": draft["id"]}).json()
        proposals = api.get(f"/api/drafts/{draft['id']}").json()["proposals"]
        assert [(p["pass"], p["rules_version"]) for p in proposals] == [("tickets", rules["version"]), ("epics", rules["version"])]

        # 3. Dry-run and run use the mapping: Spike -> Task, default labels, mapping version recorded.
        plan = api.post("/api/jira/plan", json={"backlog": tickets["backlog"]}).json()
        assert plan["mapping_version"] == 2
        assert {s["body"]["fields"]["issuetype"]["name"] for s in plan["steps"] if s["kind"] == "ticket"} == {"Story", "Task"}
        run = api.post("/api/jira/runs", json={"backlog": tickets["backlog"], "draft_id": draft["id"]}).json()
        assert run["status"] == "partial" and run["mapping_versions"] == [2]  # the bad points field was rejected
        assert "customfield_99999" in run["error"]

        # 4. Someone edits the mapping mid-run: a plain resume keeps the run's mapping (and fails the same way).
        mapping["story_points_field"] = "customfield_10016"
        fixed = put(api, "jira_mapping", mapping, author="Lee")
        pinned = api.post(f"/api/jira/runs/{run['id']}/resume").json()
        assert pinned["status"] == "partial" and pinned["mapping_version"] == 2 and pinned["active_mapping_version"] == fixed["version"]

        # 5. Resume with the current mapping finishes without duplicates.
        done = api.post(f"/api/jira/runs/{run['id']}/resume", json={"use_current_mapping": True}).json()
        assert done["status"] == "completed" and done["mapping_versions"] == [2, fixed["version"]]
        assert len(fake.issues) == 11 and all(len(keys) == 1 for keys in fake.issues_by_summary().values())
        assert all("spec2backlog" in fields["labels"] and done["label"] in fields["labels"] for fields in fake.issues.values())
        assert api.get(f"/api/drafts/{draft['id']}").json()["runs"][0]["status"] == "completed"
