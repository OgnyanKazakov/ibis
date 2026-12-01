from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from spec2backlog.config import load_settings
from spec2backlog.llm import FakeLLMClient
from spec2backlog.main import create_app


def client(tmp_path: Path) -> TestClient:
    settings = load_settings(llm_provider="fake", database_path=tmp_path / "app.db")
    return TestClient(create_app(settings, FakeLLMClient()))


def save_body(draft: dict[str, Any], **changes: Any) -> dict[str, Any]:
    body = {k: draft[k] for k in ("title", "spec_text", "project_key", "extra_instructions", "step", "backlog")}
    return body | {"base_revision": draft["revision"]} | changes


def test_create_list_read(tmp_path: Path) -> None:
    api = client(tmp_path)
    older = api.post("/api/drafts", json={"spec_text": "# Older", "project_key": "EXP"}).json()
    created = api.post("/api/drafts", json={"spec_text": "# Expense approvals\nBody", "project_key": "EXP"})
    assert created.status_code == 201
    draft = created.json()
    assert (draft["title"], draft["revision"], draft["step"], draft["runs"]) == ("Expense approvals", 1, "spec", [])

    listing = api.get("/api/drafts").json()
    assert [d["id"] for d in listing] == [draft["id"], older["id"]]
    assert listing[0] == {k: draft[k] for k in ("id", "title", "project_key", "step", "revision", "updated_at")}
    assert api.get(f"/api/drafts/{draft['id']}").json()["spec_text"] == "# Expense approvals\nBody"


def test_save_accepts_incomplete_backlog(tmp_path: Path) -> None:
    api = client(tmp_path)
    draft = api.post("/api/drafts", json={"spec_text": "s", "project_key": "EXP"}).json()
    backlog = {"project_key": "EXP", "epics": [{"local_id": "E1", "summary": ""}], "open_questions": []}
    saved = api.put(f"/api/drafts/{draft['id']}", json=save_body(draft, backlog=backlog, step="epics"))
    assert saved.status_code == 200 and saved.json()["revision"] == 2
    assert api.get(f"/api/drafts/{draft['id']}").json()["backlog"] == backlog


def test_two_tabs_conflict(tmp_path: Path) -> None:
    api = client(tmp_path)
    loaded = api.post("/api/drafts", json={"spec_text": "s", "project_key": "EXP"}).json()  # both tabs: rev 1
    tab_a = api.put(f"/api/drafts/{loaded['id']}", json=save_body(loaded, title="A"))
    assert tab_a.json()["revision"] == 2
    tab_b = api.put(f"/api/drafts/{loaded['id']}", json=save_body(loaded, title="B"))
    assert tab_b.status_code == 409
    body = tab_b.json()
    assert body["error"] == "draft_conflict"
    assert (body["current"]["revision"], body["current"]["title"]) == (2, "A")


def test_non_object_backlog_is_422(tmp_path: Path) -> None:
    api = client(tmp_path)
    draft = api.post("/api/drafts", json={"spec_text": "s", "project_key": "EXP"}).json()
    response = api.put(f"/api/drafts/{draft['id']}", json=save_body(draft, backlog=[1, 2]))
    assert response.status_code == 422


def test_oversized_body_is_413_and_draft_unchanged(tmp_path: Path) -> None:
    api = client(tmp_path)
    draft = api.post("/api/drafts", json={"spec_text": "small", "project_key": "EXP"}).json()
    big = "x" * (3 * 1024 * 1024)
    response = api.put(f"/api/drafts/{draft['id']}", json=save_body(draft, spec_text=big))
    assert response.status_code == 413 and response.json()["error"] == "draft_too_large"
    assert api.post("/api/drafts", json={"spec_text": big, "project_key": "EXP"}).status_code == 413
    stored = api.get(f"/api/drafts/{draft['id']}").json()
    assert (stored["spec_text"], stored["revision"]) == ("small", 1)
    assert len(api.get("/api/drafts").json()) == 1


def test_unknown_and_deleted_draft_404(tmp_path: Path) -> None:
    api = client(tmp_path)
    draft = api.post("/api/drafts", json={"spec_text": "s", "project_key": "EXP"}).json()
    assert api.delete(f"/api/drafts/{draft['id']}").status_code == 204
    for method, path, body in [
        ("get", f"/api/drafts/{draft['id']}", None),
        ("put", f"/api/drafts/{draft['id']}", save_body(draft)),
        ("delete", f"/api/drafts/{draft['id']}", None),
        ("get", "/api/drafts/nope", None),
    ]:
        response = api.request(method, path, json=body)
        assert response.status_code == 404 and response.json()["error"] == "draft_not_found"


def test_create_copy_with_step_and_backlog(tmp_path: Path) -> None:
    api = client(tmp_path)
    backlog = {"project_key": "EXP", "epics": [], "open_questions": []}
    copy = api.post(
        "/api/drafts",
        json={"spec_text": "# S", "project_key": "EXP", "title": "Copy of S", "step": "tickets", "backlog": backlog},
    ).json()
    assert (copy["title"], copy["step"], copy["backlog"]) == ("Copy of S", "tickets", backlog)
