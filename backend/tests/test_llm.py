import copy
import json
from typing import Any

import pytest

from conftest import FIXTURES
from spec2backlog.config import Settings, load_settings
from spec2backlog.llm import (
    ChatMessage,
    FakeLLMClient,
    FakeScriptExhausted,
    LLMValidationError,
    VLLMClient,
    create_llm_client,
    parse_structured,
)
from spec2backlog.schema import Backlog

MESSAGES: list[ChatMessage] = [
    {"role": "system", "content": "Return a backlog as JSON."},
    {"role": "user", "content": "Spec text"},
]


@pytest.fixture
def sample() -> dict[str, Any]:
    return json.loads((FIXTURES / "sample_backlog.json").read_text())


@pytest.fixture
def invalid_sample(sample: dict[str, Any]) -> dict[str, Any]:
    bad = copy.deepcopy(sample)
    bad["epics"][0]["tickets"][0]["summary"] = "z" * 121
    return bad


# --- Shared validation -------------------------------------------------------


def test_valid_response_returns_typed_data(sample: dict[str, Any]) -> None:
    result = parse_structured(json.dumps(sample), Backlog)
    assert isinstance(result, Backlog)
    assert result.project_key == "EXP"


def test_invalid_field_keeps_raw_and_names_field(invalid_sample: dict[str, Any]) -> None:
    raw = json.dumps(invalid_sample)
    with pytest.raises(LLMValidationError) as exc:
        parse_structured(raw, Backlog)
    assert exc.value.raw == raw
    assert any(e.startswith("epics.0.tickets.0.summary:") for e in exc.value.errors)


def test_non_json_response_keeps_raw() -> None:
    raw = "Sure! Here is your backlog: ..."
    with pytest.raises(LLMValidationError) as exc:
        parse_structured(raw, Backlog)
    assert exc.value.raw == raw
    assert exc.value.errors


# --- Fake client -------------------------------------------------------------


async def test_scripted_responses_in_order(sample: dict[str, Any], invalid_sample: dict[str, Any]) -> None:
    client = FakeLLMClient([invalid_sample, sample])
    with pytest.raises(LLMValidationError):
        await client.complete_structured(MESSAGES, Backlog)
    result = await client.complete_structured(MESSAGES, Backlog)
    assert isinstance(result, Backlog)
    assert client.remaining == 0


async def test_requests_are_recorded(sample: dict[str, Any]) -> None:
    client = FakeLLMClient([Backlog.model_validate(sample)])
    await client.complete_structured(MESSAGES, Backlog)
    assert len(client.calls) == 1
    assert client.calls[0].messages == MESSAGES
    assert client.calls[0].schema is Backlog


async def test_script_exhausted_fails_clearly() -> None:
    client = FakeLLMClient()
    with pytest.raises(FakeScriptExhausted, match="no scripted response remains"):
        await client.complete_structured(MESSAGES, Backlog)
    assert len(client.calls) == 1  # the request is still recorded


async def test_raw_string_responses_pass_through_unchanged() -> None:
    client = FakeLLMClient(["not json"])
    with pytest.raises(LLMValidationError) as exc:
        await client.complete_structured(MESSAGES, Backlog)
    assert exc.value.raw == "not json"


# --- Provider selection ------------------------------------------------------


def test_fake_provider_selected(fake_settings: Settings) -> None:
    assert isinstance(create_llm_client(fake_settings), FakeLLMClient)


def test_vllm_provider_selected() -> None:
    settings = load_settings(llm_provider="vllm", vllm_base_url="http://vllm:8000/v1", vllm_model="m")
    assert isinstance(create_llm_client(settings), VLLMClient)
