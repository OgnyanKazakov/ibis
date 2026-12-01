"""Response schemas for each model pass. They reuse the backlog field definitions."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from spec2backlog.schema import EpicDraft, Ticket

MIN_EPICS = 2
MAX_EPICS = 8

_OPEN_QUESTIONS = (
    "Gaps or ambiguities found in the spec that affect this breakdown. "
    "List them here instead of inventing requirements."
)


class EpicsResponse(BaseModel):
    """Pass 1: the epics proposed for the whole spec."""

    model_config = ConfigDict(extra="forbid")

    epics: list[EpicDraft] = Field(
        min_length=MIN_EPICS,
        max_length=MAX_EPICS,
        description=f"Between {MIN_EPICS} and {MAX_EPICS} epics, in working order, without tickets.",
    )
    open_questions: list[str] = Field(description=_OPEN_QUESTIONS)


class TicketsResponse(BaseModel):
    """Pass 2: the tickets (with sub-tasks) proposed for one epic."""

    model_config = ConfigDict(extra="forbid")

    tickets: list[Ticket] = Field(description="Ordered tickets of the target epic, each with its sub-tasks.")
    open_questions: list[str] = Field(description=_OPEN_QUESTIONS)
