"""The scripted fake model a running service can load (LLM_FAKE_SCRIPT)."""

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from conftest import FIXTURES
from spec2backlog.config import ConfigError, load_settings
from spec2backlog.llm import create_llm_client
from spec2backlog.llm.fake import ScriptedFakeLLM
from spec2backlog.main import create_app

RESPONSES: list[dict[str, Any]] = json.loads((FIXTURES / "sample_fake_responses.json").read_text())


def script_file(tmp_path: Path, epics: list[Any], tickets: dict[str, list[Any]]) -> Path:
    path = tmp_path / "script.json"
    path.write_text(json.dumps({"epics": epics, "tickets": tickets}))
    return path


def app(tmp_path: Path, script: Path) -> TestClient:
    settings = load_settings(llm_provider="fake", llm_fake_script=script, database_path=tmp_path / "app.db")
    return TestClient(create_app(settings))  # the real factory, as in a running service


def epics_only_backlog() -> dict[str, Any]:
    backlog = json.loads((FIXTURES / "sample_backlog.json").read_text())
    for epic in backlog["epics"]:
        epic["tickets"] = []
    return backlog


def test_factory_builds_the_scripted_model(tmp_path: Path) -> None:
    script = script_file(tmp_path, [RESPONSES[0]], {})
    assert isinstance(create_llm_client(load_settings(llm_provider="fake", llm_fake_script=script)), ScriptedFakeLLM)


def test_ticket_answers_routed_by_epic_whatever_the_order(tmp_path: Path) -> None:
    api = app(tmp_path, script_file(tmp_path, [RESPONSES[0]], {"E1": [RESPONSES[1]], "E2": [RESPONSES[2]], "E3": [RESPONSES[3]]}))
    backlog = epics_only_backlog()
    second = api.post("/api/propose/tickets", json={"spec_text": "# PRD", "backlog": backlog, "epic_ids": ["E2"]}).json()
    assert second["backlog"]["epics"][1]["tickets"][0]["summary"] == RESPONSES[2]["tickets"][0]["summary"]
    rest = api.post("/api/propose/tickets", json={"spec_text": "# PRD", "backlog": backlog, "epic_ids": ["E3", "E1"]}).json()
    assert rest["failures"] == []
    assert rest["backlog"]["epics"][0]["tickets"][0]["summary"] == RESPONSES[1]["tickets"][0]["summary"]
    assert rest["backlog"]["epics"][2]["tickets"][0]["summary"] == RESPONSES[3]["tickets"][0]["summary"]


def test_used_up_script_is_model_unavailable(tmp_path: Path) -> None:
    api = app(tmp_path, script_file(tmp_path, [RESPONSES[0]], {}))
    first = api.post("/api/propose/epics", json={"spec_text": "# PRD", "project_key": "LM"})
    assert first.status_code == 200 and len(first.json()["epics"]) == 3
    second = api.post("/api/propose/epics", json={"spec_text": "# PRD", "project_key": "LM"})
    assert second.status_code == 502 and second.json()["error"] == "model_unavailable"


def test_used_up_epic_is_a_per_epic_failure(tmp_path: Path) -> None:
    api = app(tmp_path, script_file(tmp_path, [], {"E1": [RESPONSES[1]]}))
    result = api.post("/api/propose/tickets", json={"spec_text": "# PRD", "backlog": epics_only_backlog(), "epic_ids": ["E1", "E2"]})
    assert result.status_code == 200  # like a real outage: only E2 fails, with a retry in the UI
    body = result.json()
    assert [(f["epic_id"], f["kind"]) for f in body["failures"]] == [("E2", "model_unavailable")]
    assert body["backlog"]["epics"][0]["tickets"] and body["backlog"]["epics"][1]["tickets"] == []


def test_invalid_scripted_answer_is_validated(tmp_path: Path) -> None:
    api = app(tmp_path, script_file(tmp_path, [{"epics": []}, {"epics": []}], {}))
    response = api.post("/api/propose/epics", json={"spec_text": "# PRD", "project_key": "LM"})
    assert response.status_code == 502 and response.json()["error"] == "invalid_model_output"


@pytest.mark.parametrize(
    ("content", "expected"),
    [("not json", "not valid JSON"), (json.dumps({"epics": {}}), '"epics" list'), (None, "does not exist")],
)
def test_bad_script_fails_startup_naming_the_setting(tmp_path: Path, content: str | None, expected: str) -> None:
    path = tmp_path / "script.json"
    if content is not None:
        path.write_text(content)
    with pytest.raises(ConfigError) as err:
        load_settings(llm_provider="fake", llm_fake_script=path)
    assert "LLM_FAKE_SCRIPT" in str(err.value) and expected in str(err.value)
