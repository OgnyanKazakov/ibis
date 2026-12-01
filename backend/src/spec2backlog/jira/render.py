"""Issue descriptions as Jira wiki markup (REST v2 on Cloud and Data Center), and label cleanup."""

from __future__ import annotations

import re
from collections.abc import Sequence

from spec2backlog.schema import EpicDraft, Subtask, Ticket

_WHITESPACE = re.compile(r"\s+")


def sanitize_label(label: str) -> str:
    """Jira labels cannot contain spaces."""
    return _WHITESPACE.sub("-", label.strip())


def _section(title: str, items: Sequence[str]) -> str:
    body = "\n".join(f"* {item}" for item in items) if items else "_None listed._"
    return f"h3. {title}\n{body}"


def _footer(run_label: str) -> str:
    return f"----\n_Created by Spec-to-Backlog (run {run_label})_"


def epic_description(epic: EpicDraft, run_label: str) -> str:
    return "\n\n".join(
        [
            f"h3. Goal\n{epic.goal}",
            _section("In scope", epic.in_scope),
            _section("Out of scope", epic.out_of_scope),
            _section("Acceptance criteria", epic.acceptance_criteria),
            _footer(run_label),
        ]
    )


def ticket_description(ticket: Ticket, run_label: str) -> str:
    return "\n\n".join([ticket.description, _section("Acceptance criteria", ticket.acceptance_criteria), _footer(run_label)])


def subtask_description(subtask: Subtask, run_label: str) -> str:
    return "\n\n".join([subtask.description, _footer(run_label)])
