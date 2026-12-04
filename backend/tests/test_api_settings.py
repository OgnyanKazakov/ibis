from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from conftest import REPO_ROOT
from spec2backlog.config import load_settings
from spec2backlog.llm import FakeLLMClient
from spec2backlog.main import create_app

TICKETS_PROMPT = (REPO_ROOT / "prompts" / "tickets.md").read_text()


def client(tmp_path: Path, **settings: Any) -> TestClient:
    return TestClient(create_app(load_settings(llm_provider="fake", database_path=tmp_path / "app.db", **settings), FakeLLMClient()))


def test_seeded_on_startup_and_listed(tmp_path: Path) -> None:
    api = client(tmp_path)
    listing = api.get("/api/settings").json()
    assert [(d["document"], d["version"], d["author"]) for d in listing] == [
        ("rules", 1, "seed"),
        ("prompt_epics", 1, "seed"),
        ("prompt_tickets", 1, "seed"),
        ("jira_mapping", 1, "seed"),
        ("review_checks", 1, "seed"),
    ]
    mapping = api.get("/api/settings/jira_mapping").json()["content"]
    assert mapping["issue_types"]["Sub-task"] == "Sub-task" and mapping["link_type"] == "Blocks"


def test_save_and_read_back(tmp_path: Path) -> None:
    api = client(tmp_path)
    saved = api.put("/api/settings/rules", json={"base_version": 1, "author": "Dana", "note": "5-point stories", "content": "Stories are at most 5 points"})
    assert saved.status_code == 201 and saved.json()["version"] == 2
    active = api.get("/api/settings/rules").json()
    assert (active["content"], active["author"], active["note"]) == ("Stories are at most 5 points", "Dana", "5-point stories")
    assert [v["version"] for v in api.get("/api/settings/rules/versions").json()] == [2, 1]
    assert "content" not in api.get("/api/settings/rules/versions").json()[0]
    assert api.get("/api/settings/rules/versions/1").json()["author"] == "seed"


def test_unknown_document_and_version_404(tmp_path: Path) -> None:
    api = client(tmp_path)
    assert api.get("/api/settings/model").status_code == 404
    assert api.get("/api/settings/model").json()["error"] == "unknown_document"
    assert api.get("/api/settings/rules/versions/9").status_code == 404
    assert api.put("/api/settings/model", json={"base_version": 1, "author": "a", "content": "x"}).status_code == 404


def test_stale_save_409_with_current(tmp_path: Path) -> None:
    api = client(tmp_path)
    api.put("/api/settings/rules", json={"base_version": 1, "author": "Ana", "content": "v2"})
    stale = api.put("/api/settings/rules", json={"base_version": 1, "author": "Ben", "content": "v2b"})
    assert stale.status_code == 409
    assert stale.json()["error"] == "settings_conflict"
    assert (stale.json()["current"]["version"], stale.json()["current"]["content"]) == (2, "v2")


def test_invalid_prompt_422_keeps_active(tmp_path: Path) -> None:
    api = client(tmp_path)
    before = api.get("/api/settings/prompt_tickets").json()
    bad = api.put(
        "/api/settings/prompt_tickets",
        json={"base_version": 1, "author": "Dana", "content": TICKETS_PROMPT.replace("{{epic}}", "")},
    )
    assert bad.status_code == 422 and bad.json()["error"] == "invalid_settings"
    assert any("{{epic}}" in p["message"] for p in bad.json()["problems"])
    assert api.get("/api/settings/prompt_tickets").json() == before


def test_invalid_mapping_names_field(tmp_path: Path) -> None:
    api = client(tmp_path)
    mapping = api.get("/api/settings/jira_mapping").json()["content"] | {"story_points_field": "points"}
    bad = api.put("/api/settings/jira_mapping", json={"base_version": 1, "author": "Dana", "content": mapping})
    assert bad.status_code == 422
    assert [p["field"] for p in bad.json()["problems"]] == ["story_points_field"]


def test_too_large_413(tmp_path: Path) -> None:
    api = client(tmp_path)
    response = api.put("/api/settings/rules", json={"base_version": 1, "author": "a", "content": "x" * (210 * 1024)})
    assert response.status_code == 413


def test_restore_and_diff(tmp_path: Path) -> None:
    api = client(tmp_path)
    seed = api.get("/api/settings/rules").json()["content"]
    api.put("/api/settings/rules", json={"base_version": 1, "author": "Ana", "content": seed.rstrip("\n") + "\nExtra rule\n"})
    restored = api.post("/api/settings/rules/versions/1/restore", json={"base_version": 2, "author": "Lee"})
    assert restored.status_code == 201
    assert (restored.json()["version"], restored.json()["note"], restored.json()["content"]) == (3, "Restored version 1", seed)

    diff = api.get("/api/settings/rules/diff", params={"from": 1, "to": 2}).json()
    assert [line for line in diff["lines"] if line["op"] != "equal"] == [{"op": "add", "text": "Extra rule"}]
    against_active = api.get("/api/settings/rules/diff", params={"from": 2}).json()
    assert against_active["to_version"] == 3
    assert [line for line in against_active["lines"] if line["op"] != "equal"] == [{"op": "remove", "text": "Extra rule"}]
    stale_restore = api.post("/api/settings/rules/versions/1/restore", json={"base_version": 2, "author": "Lee"})
    assert stale_restore.status_code == 409


def test_existing_database_not_reseeded(tmp_path: Path) -> None:
    client(tmp_path).put("/api/settings/rules", json={"base_version": 1, "author": "Dana", "content": "mine"})
    again = client(tmp_path)  # a restart
    assert again.get("/api/settings/rules").json()["content"] == "mine"
