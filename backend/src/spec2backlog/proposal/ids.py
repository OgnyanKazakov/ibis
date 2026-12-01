"""Deterministic local IDs: E<n>, E<n>-T<n>, E<n>-T<n>-S<n>.

The model's own IDs are only hints. Code assigns the final IDs and rewrites
``depends_on`` with the same mapping. References it cannot resolve are kept
unchanged, so review warnings can flag them later.
"""

from __future__ import annotations

from collections.abc import Sequence

from spec2backlog.schema import Epic, EpicDraft, Ticket


def renumber_epic_drafts(epics: Sequence[EpicDraft]) -> list[EpicDraft]:
    return [e.model_copy(update={"local_id": f"E{i}"}) for i, e in enumerate(epics, 1)]


def normalize_tickets(epic_id: str, tickets: Sequence[Ticket]) -> list[Ticket]:
    """Renumber one model response's tickets under ``epic_id``; remap deps within it."""
    mapping: dict[str, str] = {}
    for i, t in enumerate(tickets, 1):
        mapping.setdefault(t.local_id, f"{epic_id}-T{i}")
    return [_renumbered(t, f"{epic_id}-T{i}", mapping) for i, t in enumerate(tickets, 1)]


def renumber_backlog(epics: Sequence[Epic]) -> tuple[list[Epic], dict[str, str]]:
    """Renumber a whole backlog whose IDs are already unique. Returns (epics, old->new)."""
    mapping: dict[str, str] = {}
    for i, epic in enumerate(epics, 1):
        mapping[epic.local_id] = f"E{i}"
        for j, ticket in enumerate(epic.tickets, 1):
            mapping[ticket.local_id] = f"E{i}-T{j}"
    renumbered = [
        epic.model_copy(
            update={
                "local_id": f"E{i}",
                "tickets": [_renumbered(t, f"E{i}-T{j}", mapping) for j, t in enumerate(epic.tickets, 1)],
            }
        )
        for i, epic in enumerate(epics, 1)
    ]
    return renumbered, mapping


def _renumbered(ticket: Ticket, new_id: str, mapping: dict[str, str]) -> Ticket:
    return ticket.model_copy(
        update={
            "local_id": new_id,
            "depends_on": [mapping.get(d, d) for d in ticket.depends_on],
            "subtasks": [
                s.model_copy(update={"local_id": f"{new_id}-S{k}"}) for k, s in enumerate(ticket.subtasks, 1)
            ],
        }
    )
