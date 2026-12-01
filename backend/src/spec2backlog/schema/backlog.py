"""Backlog data model: Epic -> Ticket -> Sub-task, plus open questions.

The same models describe what the LLM proposes and what the TL edits. Field
descriptions are part of the contract: they go into the JSON Schema used for
vLLM structured outputs and into the prompts.

Dependency integrity (missing targets, cycles) is deliberately not validated
here. It is reported as review warnings instead, so an imperfect proposal can
still be loaded and fixed in the UI.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

SUMMARY_MAX_LENGTH = 120

TicketType = Literal["Story", "Task", "Spike", "Bug"]
EstimatePoints = Literal[1, 2, 3, 5, 8]


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _summary_field(what: str) -> object:
    return Field(
        min_length=1,
        max_length=SUMMARY_MAX_LENGTH,
        description=f"One-line {what} title, at most {SUMMARY_MAX_LENGTH} characters, starting with a verb.",
    )


class Subtask(_StrictModel):
    local_id: str = Field(
        min_length=1,
        description='Unique ID within the backlog, e.g. "E1-T3-S1" (sub-task 1 of ticket E1-T3).',
    )
    summary: str = _summary_field("sub-task")  # type: ignore[assignment]
    description: str = Field(description="What exactly to do for this step of the parent ticket.")


class Ticket(_StrictModel):
    local_id: str = Field(
        min_length=1,
        description='Unique ID within the backlog, e.g. "E1-T3" (ticket 3 of epic E1). Used by depends_on.',
    )
    type: TicketType = Field(
        description="Story = user-facing vertical slice; Task = enabling/technical work; "
        "Spike = time-boxed investigation of an unknown; Bug = defect fix."
    )
    summary: str = _summary_field("ticket")  # type: ignore[assignment]
    description: str = Field(description="Context and what to build, grounded in the spec.")
    acceptance_criteria: list[str] = Field(
        min_length=1,
        description="Testable acceptance criteria, Given/When/Then preferred. At least one.",
    )
    estimate_points: EstimatePoints | None = Field(
        default=None,
        description="Story points on the 1, 2, 3, 5, 8 scale, or null if unknown. Above 8 means split the ticket.",
    )
    labels: list[str] = Field(default_factory=list, description="Jira labels to apply to the ticket.")
    depends_on: list[str] = Field(
        default_factory=list,
        description="local_ids of tickets that must be done before this one (created as Jira 'blocks' links).",
    )
    subtasks: list[Subtask] = Field(
        default_factory=list,
        description="Ordered implementation steps for this ticket. Sub-tasks cannot have sub-tasks.",
    )


class EpicDraft(_StrictModel):
    """An epic without tickets, as proposed in pass 1."""

    local_id: str = Field(min_length=1, description='Unique ID within the backlog, e.g. "E1".')
    summary: str = _summary_field("epic")  # type: ignore[assignment]
    goal: str = Field(description="The user-facing outcome this epic delivers.")
    in_scope: list[str] = Field(description="What this epic includes.")
    out_of_scope: list[str] = Field(description="What this epic explicitly does not include.")
    acceptance_criteria: list[str] = Field(description="Conditions under which the epic is done.")


class Epic(EpicDraft):
    tickets: list[Ticket] = Field(default_factory=list, description="Ordered tickets of this epic.")


class Backlog(_StrictModel):
    project_key: str = Field(min_length=1, description='Jira project key the backlog targets, e.g. "PAY".')
    epics: list[Epic] = Field(description="Ordered epics of the backlog.")
    open_questions: list[str] = Field(
        description="Gaps or ambiguities found in the spec. List them here instead of inventing requirements."
    )

    def iter_local_ids(self) -> Iterator[str]:
        for epic in self.epics:
            yield epic.local_id
            for ticket in epic.tickets:
                yield ticket.local_id
                for subtask in ticket.subtasks:
                    yield subtask.local_id

    @model_validator(mode="after")
    def _local_ids_unique(self) -> Backlog:
        duplicates = sorted(i for i, n in Counter(self.iter_local_ids()).items() if n > 1)
        if duplicates:
            raise ValueError(f"duplicate local_id(s): {', '.join(duplicates)}")
        return self
