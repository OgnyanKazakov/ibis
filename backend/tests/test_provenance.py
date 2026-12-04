"""Proposal provenance: versions and model recorded per proposal, listed on the draft."""

import json
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from conftest import FIXTURES
from spec2backlog.config import load_settings
from spec2backlog.llm import FakeLLMClient
from spec2backlog.main import create_app

RESPONSES: list[dict[str, Any]] = json.loads((FIXTURES / "sample_fake_responses.json").read_text())


def setup(tmp_path: Path, responses: list[Any], **settings: Any) -> tuple[TestClient, FakeLLMClient]:
    llm = FakeLLMClient(responses)
    api = TestClient(create_app(load_settings(llm_provider="fake", database_path=tmp_path / "app.db", **settings), llm))
    return api, llm


def bump(api: TestClient, document: str, times: int) -> None:
    for _ in range(times):
        active = api.get(f"/api/settings/{document}").json()
        content = active["content"] + "\n<!-- bump -->" if document != "jira_mapping" else active["content"]
        api.put(f"/api/settings/{document}", json={"base_version": active["version"], "author": "t", "content": content})


def test_versions_returned_and_recorded_on_the_draft(tmp_path: Path) -> None:
    api, _ = setup(tmp_path, [RESPONSES[0], RESPONSES[2]])
    bump(api, "rules", 3)  # rules v4
    bump(api, "prompt_epics", 1)  # epics prompt v2
    draft = api.post("/api/drafts", json={"spec_text": "# PRD", "project_key": "LM"}).json()

    epics = api.post("/api/propose/epics", json={"spec_text": "# PRD", "project_key": "LM", "draft_id": draft["id"]}).json()
    assert epics["versions"] == {"rules": 4, "prompt": 2} and epics["model"] == "fake"

    backlog = {"project_key": "LM", "epics": [e | {"tickets": []} for e in epics["epics"]], "open_questions": []}
    api.post(
        "/api/propose/tickets",
        json={"spec_text": "# PRD", "backlog": backlog, "epic_ids": ["E2"], "draft_id": draft["id"]},
    )
    proposals = api.get(f"/api/drafts/{draft['id']}").json()["proposals"]
    assert [(p["pass"], p["epic_ids"], p["rules_version"], p["prompt_version"], p["model"]) for p in proposals] == [
        ("tickets", ["E2"], 4, 1, "fake"),
        ("epics", [], 4, 2, "fake"),
    ]


def test_rejected_requests_record_nothing(tmp_path: Path) -> None:
    api, llm = setup(tmp_path, [], vllm_max_context_tokens=8192, llm_max_output_tokens=4096)
    draft = api.post("/api/drafts", json={"spec_text": "# PRD", "project_key": "LM"}).json()
    unknown = api.post("/api/propose/epics", json={"spec_text": "# PRD", "project_key": "LM", "draft_id": "nope"})
    assert unknown.status_code == 404 and unknown.json()["error"] == "draft_not_found"
    blank = api.post("/api/propose/epics", json={"spec_text": " ", "project_key": "LM", "draft_id": draft["id"]})
    assert blank.status_code == 422
    huge = api.post("/api/propose/epics", json={"spec_text": "x" * 100_000, "project_key": "LM", "draft_id": draft["id"]})
    assert huge.status_code == 413
    assert llm.calls == []
    assert api.get(f"/api/drafts/{draft['id']}").json()["proposals"] == []


def test_deleted_draft_keeps_records(tmp_path: Path) -> None:
    import sqlite3

    api, _ = setup(tmp_path, [RESPONSES[0]])
    draft = api.post("/api/drafts", json={"spec_text": "# PRD", "project_key": "LM"}).json()
    api.post("/api/propose/epics", json={"spec_text": "# PRD", "project_key": "LM", "draft_id": draft["id"]})
    api.delete(f"/api/drafts/{draft['id']}")
    with sqlite3.connect(tmp_path / "app.db") as conn:
        assert conn.execute("SELECT COUNT(*) FROM proposal_events WHERE draft_id = ?", (draft["id"],)).fetchone()[0] == 1


def test_without_draft_id_still_recorded(tmp_path: Path) -> None:
    import sqlite3

    api, _ = setup(tmp_path, [RESPONSES[0]])
    api.post("/api/propose/epics", json={"spec_text": "# PRD", "project_key": "LM"})
    with sqlite3.connect(tmp_path / "app.db") as conn:
        assert conn.execute("SELECT pass, draft_id FROM proposal_events").fetchall() == [("epics", None)]
