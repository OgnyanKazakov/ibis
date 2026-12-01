"""Contract for structured LLM responses.

The model only *proposes*. It gets chat messages and a target schema, never
tools, and its output is either validated data or an LLMValidationError. Retry
policy (retry once with the error appended) belongs to the caller, not here.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal, Protocol, TypedDict, TypeVar

from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)


class ChatMessage(TypedDict):
    role: Literal["system", "user", "assistant"]
    content: str


class LLMValidationError(Exception):
    """The model's output was not valid JSON for the target schema."""

    def __init__(self, raw: str, errors: list[str]) -> None:
        self.raw = raw
        self.errors = errors
        super().__init__("LLM output failed schema validation:\n" + "\n".join(f"  - {e}" for e in errors))


class ModelUnavailableError(Exception):
    """The model could not produce a complete answer: unreachable, timed out,
    returned an HTTP error, or truncated its output. Not retried automatically,
    and never carries credentials."""


class LLMClient(Protocol):
    async def complete_structured(self, messages: Sequence[ChatMessage], schema: type[T]) -> T:
        """Return the model's response validated against ``schema``.

        Raises LLMValidationError when the output is not valid JSON for ``schema``.
        """
        ...


def parse_structured(raw: str, schema: type[T]) -> T:
    """Validate raw model output against ``schema``. Shared by every provider."""
    try:
        return schema.model_validate_json(raw)
    except ValidationError as exc:
        errors = [
            f"{'.'.join(str(p) for p in err['loc']) or '<root>'}: {err['msg']}"
            for err in exc.errors(include_input=False, include_url=False)
        ]
        raise LLMValidationError(raw, errors) from None
