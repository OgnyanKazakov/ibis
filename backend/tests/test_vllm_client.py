import json
from typing import Any

import httpx
import pytest
import respx

from conftest import FIXTURES
from spec2backlog.config import Settings, load_settings
from spec2backlog.llm import ChatMessage, LLMValidationError, ModelUnavailableError, VLLMClient
from spec2backlog.schema import Backlog

BASE = "http://vllm-box:8000/v1"
API_KEY = "vllm-SECRET-key-999"
MESSAGES: list[ChatMessage] = [{"role": "user", "content": "spec"}]


@pytest.fixture
def settings() -> Settings:
    return load_settings(
        llm_provider="vllm", vllm_base_url=BASE, vllm_model="qwen-test", vllm_api_key=API_KEY
    )


@pytest.fixture
def sample_json() -> str:
    return (FIXTURES / "sample_backlog.json").read_text()


def completion(content: str, finish_reason: str = "stop") -> dict[str, Any]:
    return {
        "id": "cmpl-1",
        "object": "chat.completion",
        "created": 0,
        "model": "qwen-test",
        "choices": [
            {
                "index": 0,
                "finish_reason": finish_reason,
                "message": {"role": "assistant", "content": content},
            }
        ],
    }


@respx.mock
async def test_request_shape(settings: Settings, sample_json: str) -> None:
    route = respx.post(f"{BASE}/chat/completions").respond(json=completion(sample_json))
    await VLLMClient(settings).complete_structured(MESSAGES, Backlog)

    request = route.calls.last.request
    body = json.loads(request.content)
    assert request.headers["authorization"] == f"Bearer {API_KEY}"
    assert body["model"] == "qwen-test"
    assert body["messages"] == MESSAGES
    fmt = body["response_format"]
    assert fmt["type"] == "json_schema"
    assert fmt["json_schema"]["strict"] is True
    assert fmt["json_schema"]["schema"] == Backlog.model_json_schema()
    assert "tools" not in body and "tool_choice" not in body


@respx.mock
async def test_generation_defaults_sent(settings: Settings, sample_json: str) -> None:
    route = respx.post(f"{BASE}/chat/completions").respond(json=completion(sample_json))
    await VLLMClient(settings).complete_structured(MESSAGES, Backlog)
    body = json.loads(route.calls.last.request.content)
    assert body["chat_template_kwargs"] == {"enable_thinking": False}
    assert body["temperature"] == 0.2
    assert body["max_tokens"] == 8192


@respx.mock
async def test_valid_completion(settings: Settings, sample_json: str) -> None:
    respx.post(f"{BASE}/chat/completions").respond(json=completion(sample_json))
    result = await VLLMClient(settings).complete_structured(MESSAGES, Backlog)
    assert isinstance(result, Backlog) and result.project_key == "EXP"


@respx.mock
async def test_invalid_completion(settings: Settings) -> None:
    bad = json.dumps({"project_key": "EXP", "epics": "nope", "open_questions": []})
    respx.post(f"{BASE}/chat/completions").respond(json=completion(bad))
    with pytest.raises(LLMValidationError) as exc:
        await VLLMClient(settings).complete_structured(MESSAGES, Backlog)
    assert exc.value.raw == bad


@respx.mock
async def test_unreachable_server(settings: Settings) -> None:
    respx.post(f"{BASE}/chat/completions").mock(side_effect=httpx.ConnectError("refused"))
    with pytest.raises(ModelUnavailableError) as exc:
        await VLLMClient(settings).complete_structured(MESSAGES, Backlog)
    assert BASE in str(exc.value)
    assert API_KEY not in str(exc.value)


@respx.mock
async def test_timeout(settings: Settings) -> None:
    respx.post(f"{BASE}/chat/completions").mock(side_effect=httpx.ReadTimeout("slow"))
    with pytest.raises(ModelUnavailableError, match="LLM_TIMEOUT_SECONDS"):
        await VLLMClient(settings).complete_structured(MESSAGES, Backlog)


@respx.mock
async def test_http_error_status(settings: Settings) -> None:
    respx.post(f"{BASE}/chat/completions").respond(status_code=401, json={"error": "bad key"})
    with pytest.raises(ModelUnavailableError, match="401") as exc:
        await VLLMClient(settings).complete_structured(MESSAGES, Backlog)
    assert API_KEY not in str(exc.value)


@respx.mock
async def test_truncated_output(settings: Settings) -> None:
    respx.post(f"{BASE}/chat/completions").respond(json=completion('{"project_key": "E', "length"))
    with pytest.raises(ModelUnavailableError, match="LLM_MAX_OUTPUT_TOKENS"):
        await VLLMClient(settings).complete_structured(MESSAGES, Backlog)
