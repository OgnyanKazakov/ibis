"""The create plan: the exact, ordered Jira calls a run makes.

The dry-run shows this plan with placeholders. The runner executes the very
same steps after substituting created keys and the run label, so the preview
can't drift from what actually happens.

Placeholders: ``${E1}`` (Jira key of local item E1) and ``${RUN_LABEL}``.
"""

from __future__ import annotations

import copy
import re
from typing import Any, Literal

from pydantic import BaseModel

from spec2backlog.config import Settings
from spec2backlog.jira.flavors import flavor_for
from spec2backlog.jira.render import epic_description, sanitize_label, subtask_description, ticket_description
from spec2backlog.schema import Backlog
from spec2backlog.versions.mapping import JiraMapping

RUN_LABEL = "${RUN_LABEL}"
_PLACEHOLDER = re.compile(r"\$\{([^{}]+)\}")

StepKind = Literal["epic", "ticket", "subtask", "link"]


def key_ref(local_id: str) -> str:
    return "${" + local_id + "}"


class Step(BaseModel):
    ordinal: int
    local_id: str  # links: "<dependent>><blocker>"
    kind: StepKind
    method: str
    path: str
    body: dict[str, Any]
    summary: str | None = None  # issues only; used to adopt a lost create on resume
    blocker: str | None = None  # links only
    dependent: str | None = None  # links only


class SkippedLink(BaseModel):
    local_id: str
    depends_on: str
    reason: str


class Plan(BaseModel):
    project_key: str
    flavor: str
    steps: list[Step]
    skipped_links: list[SkippedLink]
    issue_types: list[str]  # Jira issue type names the backlog needs
    mapping_version: int | None = None  # Settings version of the Jira mapping used (None: seed values)


def dependency_link_body(link_type: str, blocker_key: str, dependent_key: str) -> dict[str, Any]:
    """"blocker blocks dependent". Jira's create-link API treats ``inwardIssue``
    as the link source, so the blocker goes there. Verify once on a real Jira."""
    return {"type": {"name": link_type}, "inwardIssue": {"key": blocker_key}, "outwardIssue": {"key": dependent_key}}


def labels_for(own: list[str], mapping: JiraMapping) -> list[str]:
    """Item labels, then the mapping's default labels, then the run label; no duplicates."""
    cleaned = [sanitize_label(label) for label in own if label.strip()]
    return list(dict.fromkeys([*cleaned, *mapping.default_labels, RUN_LABEL]))


def build_plan(
    backlog: Backlog, settings: Settings, mapping: JiraMapping | None = None, mapping_version: int | None = None
) -> Plan:
    mapping = mapping or JiraMapping.from_settings(settings)
    flavor = flavor_for(settings, mapping)
    types = mapping.issue_types
    project = {"key": backlog.project_key}
    steps: list[Step] = []
    needed: list[str] = []

    def add(kind: StepKind, local_id: str, path: str, body: dict[str, Any], **extra: Any) -> None:
        steps.append(Step(ordinal=len(steps) + 1, local_id=local_id, kind=kind, method="POST", path=path, body=body, **extra))

    def issue_type(name: str) -> dict[str, str]:
        if name not in needed:
            needed.append(name)
        return {"name": name}

    for epic in backlog.epics:
        fields = {
            "project": project,
            "issuetype": issue_type(types["Epic"]),
            "summary": epic.summary,
            "description": epic_description(epic, RUN_LABEL),
            "labels": labels_for([], mapping),
            **flavor.epic_fields(epic.summary),
        }
        add("epic", epic.local_id, "/rest/api/2/issue", {"fields": fields}, summary=epic.summary)

    for epic in backlog.epics:
        for ticket in epic.tickets:
            fields = {
                "project": project,
                "issuetype": issue_type(types[ticket.type]),
                "summary": ticket.summary,
                "description": ticket_description(ticket, RUN_LABEL),
                "labels": labels_for(ticket.labels, mapping),
                **flavor.ticket_parent_fields(key_ref(epic.local_id)),
            }
            if mapping.story_points_field and ticket.estimate_points is not None:
                fields[mapping.story_points_field] = ticket.estimate_points
            add("ticket", ticket.local_id, "/rest/api/2/issue", {"fields": fields}, summary=ticket.summary)

    for epic in backlog.epics:
        for ticket in epic.tickets:
            for subtask in ticket.subtasks:
                fields = {
                    "project": project,
                    "issuetype": issue_type(types["Sub-task"]),
                    "summary": subtask.summary,
                    "description": subtask_description(subtask, RUN_LABEL),
                    "labels": labels_for([], mapping),
                    "parent": {"key": key_ref(ticket.local_id)},
                }
                add("subtask", subtask.local_id, "/rest/api/2/issue", {"fields": fields}, summary=subtask.summary)

    ticket_ids = {t.local_id for e in backlog.epics for t in e.tickets}
    skipped: list[SkippedLink] = []
    for epic in backlog.epics:
        for ticket in epic.tickets:
            for dep in dict.fromkeys(ticket.depends_on):  # de-duplicate, keep order
                if dep == ticket.local_id:
                    skipped.append(SkippedLink(local_id=ticket.local_id, depends_on=dep, reason="depends on itself"))
                elif dep not in ticket_ids:
                    skipped.append(SkippedLink(local_id=ticket.local_id, depends_on=dep, reason="no such ticket in the backlog"))
                else:
                    body = dependency_link_body(mapping.link_type, key_ref(dep), key_ref(ticket.local_id))
                    add("link", f"{ticket.local_id}>{dep}", "/rest/api/2/issueLink", body, blocker=dep, dependent=ticket.local_id)

    return Plan(
        project_key=backlog.project_key,
        flavor=flavor.name,
        steps=steps,
        skipped_links=skipped,
        issue_types=needed,
        mapping_version=mapping_version,
    )


def substitute(body: dict[str, Any], keys: dict[str, str], run_label: str) -> dict[str, Any]:
    """Replace ``${...}`` placeholders for known keys and the run label. Anything
    else (e.g. ``${HOME}`` in user-written text) is left untouched."""

    def replace(m: re.Match[str]) -> str:
        if m.group(0) == RUN_LABEL:
            return run_label
        return keys.get(m.group(1), m.group(0))

    def fill(value: Any) -> Any:
        if isinstance(value, str):
            return _PLACEHOLDER.sub(replace, value)
        if isinstance(value, list):
            return [fill(v) for v in value]
        if isinstance(value, dict):
            return {k: fill(v) for k, v in value.items()}
        return value

    return fill(copy.deepcopy(body))  # type: ignore[no-any-return]
