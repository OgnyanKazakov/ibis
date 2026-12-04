"""Prompts and rules come from the active Settings versions (one snapshot per request)."""

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from conftest import FIXTURES
from fakes import RoutingFakeLLM
from spec2backlog.cli import main as cli
from spec2backlog.config import load_settings
from spec2backlog.llm import FakeLLMClient
from spec2backlog.main import create_app
from spec2backlog.proposal.service import ProposalService
from spec2backlog.schema import Backlog
from spec2backlog.versions.seed import seed_config
from spec2backlog.versions.source import StoredTemplateSource
from spec2backlog.versions.store import ConfigStore

RESPONSES: list[dict[str, Any]] = json.loads((FIXTURES / "sample_fake_responses.json").read_text())
SAMPLE = json.loads((FIXTURES / "sample_backlog.json").read_text())


def epics_only() -> Backlog:
    data = json.loads(json.dumps(SAMPLE))
    for epic in data["epics"]:
        epic["tickets"] = []
    return Backlog.model_validate(data)


def test_rules_saved_over_http_reach_the_next_prompt(tmp_path: Path) -> None:
    llm = FakeLLMClient([RESPONSES[0]])
    api = TestClient(create_app(load_settings(llm_provider="fake", database_path=tmp_path / "app.db"), llm))
    seed_rules = api.get("/api/settings/rules").json()["content"]
    api.put("/api/settings/rules", json={"base_version": 1, "author": "Dana", "content": seed_rules + "\nStories are at most 5 points.\n"})

    response = api.post("/api/propose/epics", json={"spec_text": "# PRD", "project_key": "LM"}).json()
    system = llm.calls[0].messages[0]["content"]
    assert "Stories are at most 5 points." in system
    assert response["versions"] == {"rules": 2, "prompt": 1}
    assert response["model"] == "fake"


class SavingDuringFirstCall(RoutingFakeLLM):
    """Saves a new rules version while the first pass-2 call is in flight."""

    def __init__(self, store: ConfigStore, scripts: dict[str, list[Any]]) -> None:
        super().__init__(scripts)
        self.store = store

    async def complete_structured(self, messages, schema):  # type: ignore[no-untyped-def]
        if not self.calls:
            active = self.store.require_active("rules")
            self.store.save("rules", base_version=active.version, author="Mid", content="MID-REQUEST RULES")
        return await super().complete_structured(messages, schema)


async def test_one_snapshot_per_request(tmp_path: Path) -> None:
    settings = load_settings(llm_provider="fake", llm_max_concurrency=1)
    store = ConfigStore(tmp_path / "app.db")
    seed_config(store, settings)
    llm = SavingDuringFirstCall(store, {f"E{i}": [RESPONSES[i]] for i in (1, 2, 3)})
    service = ProposalService(llm, settings, StoredTemplateSource(store))

    result = await service.propose_tickets(spec_text="# PRD", backlog=epics_only())
    assert len(llm.calls) == 3
    assert all("MID-REQUEST RULES" not in call.messages[0]["content"] for call in llm.calls)
    assert result.versions is not None and (result.versions.rules, result.versions.prompt) == (1, 1)
    assert store.require_active("rules").version == 2  # the save did happen, for the next request


def test_cli_uses_stored_versions(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    args = ["propose", str(FIXTURES / "sample_prd.md"), "--project", "LM", "--fake-responses", str(FIXTURES / "sample_fake_responses.json")]
    assert cli(args) == 0
    assert "settings: rules v1, epics prompt v1" in capsys.readouterr().err

    store = ConfigStore(Path("data/spec2backlog.db"))  # the CLI's DATABASE_PATH default, in the test's temp cwd
    store.save("rules", base_version=1, author="Dana", content=store.require_active("rules").content + "\nNew rule\n")
    assert cli(args) == 0
    err = capsys.readouterr().err
    assert "settings: rules v2, epics prompt v1" in err and "settings: tickets prompt v1" in err
