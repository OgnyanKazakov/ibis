"""vLLM provider: OpenAI-compatible chat completions with enforced JSON-schema output.

The model is never given tools. Its only job is to return JSON for the schema.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import httpx
import openai
from openai import AsyncOpenAI

from spec2backlog.config import Settings
from spec2backlog.llm.base import ChatMessage, ModelUnavailableError, T, parse_structured


def response_format_for(schema: type[Any]) -> dict[str, Any]:
    return {
        "type": "json_schema",
        "json_schema": {"name": schema.__name__, "schema": schema.model_json_schema(), "strict": True},
    }


class VLLMClient:
    def __init__(self, settings: Settings, http_client: httpx.AsyncClient | None = None) -> None:
        if not settings.vllm_base_url or not settings.vllm_model:
            raise ValueError("VLLM_BASE_URL and VLLM_MODEL are required for the vLLM provider")
        self._base_url = settings.vllm_base_url
        self._model = settings.vllm_model
        self._temperature = settings.llm_temperature
        self._max_tokens = settings.llm_max_output_tokens
        self._timeout = settings.llm_timeout_seconds
        self._enable_thinking = settings.vllm_enable_thinking
        api_key = settings.vllm_api_key.get_secret_value() if settings.vllm_api_key else "EMPTY"
        self._client = AsyncOpenAI(
            base_url=self._base_url,
            api_key=api_key,
            timeout=self._timeout,
            max_retries=0,  # retry policy belongs to the caller
            # Use standard httpx explicitly (recent openai releases default to a
            # vendored httpx2). One HTTP stack for vLLM and Jira, and respx can
            # mock it in tests.
            http_client=http_client or httpx.AsyncClient(timeout=self._timeout),
        )

    async def complete_structured(self, messages: Sequence[ChatMessage], schema: type[T]) -> T:
        try:
            response = await self._client.chat.completions.create(
                model=self._model,
                messages=[dict(m) for m in messages],  # type: ignore[misc]
                temperature=self._temperature,
                max_tokens=self._max_tokens,
                response_format=response_format_for(schema),  # type: ignore[arg-type]
                extra_body={"chat_template_kwargs": {"enable_thinking": self._enable_thinking}},
            )
        except openai.APITimeoutError:
            raise ModelUnavailableError(
                f"vLLM at {self._base_url} did not answer within {self._timeout:g}s (LLM_TIMEOUT_SECONDS)"
            ) from None
        except openai.APIConnectionError:
            raise ModelUnavailableError(f"Cannot reach vLLM at {self._base_url}") from None
        except openai.APIStatusError as exc:
            raise ModelUnavailableError(
                f"vLLM at {self._base_url} returned HTTP {exc.status_code}"
            ) from None

        if not response.choices:
            raise ModelUnavailableError(f"vLLM at {self._base_url} returned no choices")
        choice = response.choices[0]
        if choice.finish_reason == "length":
            raise ModelUnavailableError(
                f"Model output was truncated at {self._max_tokens} tokens; "
                "raise LLM_MAX_OUTPUT_TOKENS (and VLLM_MAX_CONTEXT_TOKENS if needed)"
            )
        return parse_structured(choice.message.content or "", schema)
