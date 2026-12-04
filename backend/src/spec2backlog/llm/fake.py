"""Deterministic, offline LLM client for tests and local development."""

from __future__ import annotations

import json
import re
from collections import deque
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from spec2backlog.llm.base import ChatMessage, ModelUnavailableError, T, parse_structured

ScriptedResponse = str | Mapping[str, Any] | BaseModel


class FakeScriptExhausted(ModelUnavailableError):
    """The fake client received a request but has no scripted response left.

    It counts as "model unavailable", so a running service treats it like an
    outage: pass 1 answers 502, and pass 2 reports only the affected epic."""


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


_EPIC_TARGET = re.compile(r"for epic (\S+?) ")


class ScriptedFakeLLM:
    """A fake model for a running service (LLM_FAKE_SCRIPT), e.g. for browser e2e tests.

    Epic proposals take the next ``epics`` answer; ticket proposals take the next
    answer listed for their target epic ID, so parallel pass-2 calls get the same
    answers in any order. Answers are validated like real model output.
    """

    def __init__(self, script: Mapping[str, Any]) -> None:
        self._epics: deque[str] = deque(_to_raw(r) for r in script.get("epics", []))
        self._tickets: dict[str, deque[str]] = {
            epic_id: deque(_to_raw(r) for r in answers) for epic_id, answers in script.get("tickets", {}).items()
        }
        self.calls: list[RecordedCall] = []

    @classmethod
    def from_file(cls, path: str | Path) -> ScriptedFakeLLM:
        return cls(json.loads(Path(path).read_text(encoding="utf-8")))

    async def complete_structured(self, messages: Sequence[ChatMessage], schema: type[T]) -> T:
        self.calls.append(RecordedCall(messages=[dict(m) for m in messages], schema=schema))  # type: ignore[misc]
        if schema.__name__ == "EpicsResponse":
            queue, what = self._epics, "epics"
        else:
            user = next((m["content"] for m in messages if m["role"] == "user"), "")
            match = _EPIC_TARGET.search(str(user))
            epic_id = match.group(1) if match else "?"
            queue, what = self._tickets.get(epic_id, deque()), f"tickets for epic {epic_id}"
        if not queue:
            raise FakeScriptExhausted(f"LLM_FAKE_SCRIPT has no {what} answer left")
        return parse_structured(queue.popleft(), schema)
