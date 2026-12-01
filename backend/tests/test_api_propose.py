import json
from typing import Any

from fastapi.testclient import TestClient

from conftest import FIXTURES, REPO_ROOT
from fakes import RoutingFakeLLM, epic_draft, ticket, tickets_response
from spec2backlog.config import load_settings
from spec2backlog.llm import FakeLLMClient
from spec2backlog.main import create_app
from spec2backlog.proposal.templates import FileTemplateSource
from spec2backlog.schema import Backlog

SPEC = (FIXTURES / "sample_prd.md").read_text()
SCRIPT = json.loads((FIXTURES / "sample_fake_responses.json").read_text())


def client(llm: Any, **settings: Any) -> TestClient:
    app = create_app(load_settings(llm_provider="fake", **settings), llm, FileTemplateSource(REPO_ROOT))
    return TestClient(app)


def draft(n: int) -> dict[str, Any]:
    return {"project_key": "EXP", "epics": [epic_draft(i) for i in range(1, n + 1)], "open_questions": []}


def test_pass1_success() -> None:
    response = client(FakeLLMClient([SCRIPT[0]])).post(
        "/api/propose/epics", json={"spec_text": SPEC, "project_key": "EXP"}
    )
    assert response.status_code == 200
    body = response.json()
    assert [e["local_id"] for e in body["epics"]] == ["E1", "E2", "E3"]
    assert len(body["open_questions"]) == 2


def test_pass1_invalid_twice_is_502() -> None:
    response = client(FakeLLMClient(["nope", "nope"])).post(
        "/api/propose/epics", json={"spec_text": SPEC, "project_key": "EXP"}
    )
    assert response.status_code == 502
    body = response.json()
    assert body["error"] == "invalid_model_output" and body["errors"] and body["raw"] == "nope"


def test_blank_spec_is_422() -> None:
    llm = FakeLLMClient()
    response = client(llm).post("/api/propose/epics", json={"spec_text": "  ", "project_key": "EXP"})
    assert response.status_code == 422 and response.json()["error"] == "invalid_input"
    assert llm.calls == []


def test_missing_field_is_422() -> None:
    assert client(FakeLLMClient()).post("/api/propose/epics", json={"spec_text": SPEC}).status_code == 422


def test_oversized_spec_is_413() -> None:
    llm = FakeLLMClient()
    response = client(llm, vllm_max_context_tokens=8192, llm_max_output_tokens=4096).post(
        "/api/propose/epics", json={"spec_text": SPEC * 20, "project_key": "EXP"}
    )
    assert response.status_code == 413
    body = response.json()
    assert body["limit"] == 8192 and body["estimated_tokens"] > 0
    assert llm.calls == []


def test_pass2_partial_failure_is_200() -> None:
    llm = RoutingFakeLLM({"E1": [tickets_response(ticket("a"))], "E2": ["bad", "bad"]})
    response = client(llm).post("/api/propose/tickets", json={"spec_text": SPEC, "backlog": draft(2)})
    assert response.status_code == 200
    body = response.json()
    assert [f["epic_id"] for f in body["failures"]] == ["E2"]
    assert body["backlog"]["epics"][0]["tickets"][0]["local_id"] == "E1-T1"
    assert body["backlog"]["epics"][1]["tickets"] == []


def test_pass2_unknown_epic_is_422() -> None:
    response = client(RoutingFakeLLM({})).post(
        "/api/propose/tickets", json={"spec_text": SPEC, "backlog": draft(2), "epic_ids": ["E7"]}
    )
    assert response.status_code == 422


def test_end_to_end_pass1_edit_pass2() -> None:
    """Pass 1, TL drops the middle epic, pass 2 for the rest."""
    api = client(FakeLLMClient([SCRIPT[0], SCRIPT[1], SCRIPT[3]]))
    epics = api.post("/api/propose/epics", json={"spec_text": SPEC, "project_key": "EXP"}).json()

    kept = [e for e in epics["epics"] if e["local_id"] != "E2"]
    backlog = {"project_key": "EXP", "epics": kept, "open_questions": epics["open_questions"]}
    response = api.post("/api/propose/tickets", json={"spec_text": SPEC, "backlog": backlog})

    assert response.status_code == 200
    body = response.json()
    assert body["failures"] == []
    result = Backlog.model_validate(body["backlog"])
    assert [e.local_id for e in result.epics] == ["E1", "E2"]
    assert result.epics[1].summary.startswith("Store receipts")  # former E3
    ids = list(result.iter_local_ids())
    assert "E1-T1-S1" in ids and "E2-T2" in ids
    assert result.epics[1].tickets[1].depends_on == ["E2-T1"]
    # pass-1 questions kept, pass-2 duplicate (lower-cased) merged away, new one appended
    assert len(result.open_questions) == 3


def test_fake_provider_without_script_is_502_model_unavailable() -> None:
    from fastapi.testclient import TestClient

    from spec2backlog.config import load_settings
    from spec2backlog.llm import FakeLLMClient
    from spec2backlog.main import create_app

    api = TestClient(create_app(load_settings(llm_provider="fake"), FakeLLMClient()))
    response = api.post("/api/propose/epics", json={"spec_text": "# PRD", "project_key": "EXP"})
    assert response.status_code == 502
    assert response.json()["error"] == "model_unavailable"
    assert "LLM_PROVIDER=fake" in response.json()["message"]
