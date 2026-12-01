"""Deterministic, offline LLM client for tests and local development."""

from __future__ import annotations

import json
from collections import deque
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel

from spec2backlog.llm.base import ChatMessage, T, parse_structured

ScriptedResponse = str | Mapping[str, Any] | BaseModel


class FakeScriptExhausted(RuntimeError):
    """The fake client received a request but has no scripted response left."""


@dataclass(frozen=True)
class RecordedCall:
    messages: list[ChatMessage]
    schema: type[BaseModel]


def _to_raw(item: ScriptedResponse) -> str:
    if isinstance(item, str):
        return item  # sent as-is, so tests can script invalid or non-JSON output
    if isinstance(item, BaseModel):
        return item.model_dump_json()
    return json.dumps(item)


class FakeLLMClient:
    """Returns scripted responses in order and records every request.

    Responses go through the same validation as a real provider, so a scripted
    invalid response produces LLMValidationError exactly like bad model output.
    """

    def __init__(self, responses: Iterable[ScriptedResponse] = ()) -> None:
        self._script: deque[str] = deque(_to_raw(r) for r in responses)
        self.calls: list[RecordedCall] = []

    def add_response(self, response: ScriptedResponse) -> None:
        self._script.append(_to_raw(response))

    @property
    def remaining(self) -> int:
        return len(self._script)

    async def complete_structured(self, messages: Sequence[ChatMessage], schema: type[T]) -> T:
        self.calls.append(RecordedCall(messages=[dict(m) for m in messages], schema=schema))  # type: ignore[misc]
        if not self._script:
            raise FakeScriptExhausted(
                f"FakeLLMClient: no scripted response remains (request #{len(self.calls)} "
                f"for {schema.__name__})"
            )
        return parse_structured(self._script.popleft(), schema)
