"""Test doubles for proposal tests."""

from __future__ import annotations

import asyncio
import json
import re
from collections import defaultdict, deque
from collections.abc import Sequence
from typing import Any

from pydantic import BaseModel

from spec2backlog.llm import ChatMessage, ModelUnavailableError, RecordedCall, parse_structured

EPIC_TARGET = re.compile(r"for epic (E\d+)")


def epic_draft(i: int, summary: str | None = None) -> dict[str, Any]:
    return {
        "local_id": f"E{i}",
        "summary": summary or f"Deliver outcome {i}",
        "goal": f"Goal {i}",
        "in_scope": [f"in {i}"],
        "out_of_scope": [],
        "acceptance_criteria": [f"done {i}"],
    }


def ticket(local_id: str, summary: str = "Implement thing", **extra: Any) -> dict[str, Any]:
    data = {
        "local_id": local_id,
        "type": "Story",
        "summary": summary,
        "description": "d",
        "acceptance_criteria": ["Given x, when y, then z"],
    }
    data.update(extra)
    return data


def tickets_response(*tickets: dict[str, Any], questions: Sequence[str] = ()) -> dict[str, Any]:
    return {"tickets": list(tickets), "open_questions": list(questions)}


class RoutingFakeLLM:
    """Pass-2 fake that answers by target epic (from the user message), so results
    don't depend on scheduling order. Tracks peak concurrency.

    A scripted item may be a dict/str response or an Exception instance to raise.
    """

    def __init__(self, scripts: dict[str, list[Any]], delay: float = 0.0) -> None:
        self.scripts = {k: deque(v) for k, v in scripts.items()}
        self.delay = delay
        self.calls: list[RecordedCall] = []
        self.calls_by_epic: dict[str, int] = defaultdict(int)
        self.in_flight = 0
        self.peak = 0

    async def complete_structured(self, messages: Sequence[ChatMessage], schema: type[BaseModel]) -> Any:
        self.calls.append(RecordedCall(messages=[dict(m) for m in messages], schema=schema))  # type: ignore[misc]
        match = EPIC_TARGET.search(messages[1]["content"])
        assert match, "pass-2 user message must name the target epic"
        epic_id = match.group(1)
        self.calls_by_epic[epic_id] += 1
        self.in_flight += 1
        self.peak = max(self.peak, self.in_flight)
        try:
            await asyncio.sleep(self.delay)
            item = self.scripts[epic_id].popleft()
        finally:
            self.in_flight -= 1
        if isinstance(item, Exception):
            raise item
        return parse_structured(item if isinstance(item, str) else json.dumps(item), schema)


__all__ = ["ModelUnavailableError", "RoutingFakeLLM", "epic_draft", "ticket", "tickets_response"]
