"""The Jira mapping: how backlog items map onto a Jira project's types and fields.

Editable in Settings and versioned. ``.env`` values only seed version 1.
"""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from spec2backlog.config import Settings
from spec2backlog.jira.render import sanitize_label

ISSUE_KINDS = ("Epic", "Story", "Task", "Spike", "Bug", "Sub-task")
FIELD_ID = re.compile(r"^customfield_\d+$")

# Where each mapping value lives in the UI, for messages that tell the TL what to change.
SETTINGS_LABELS = {
    **{kind: f"Settings → Jira mapping → {kind}" for kind in ISSUE_KINDS},
    "story_points_field": "Settings → Jira mapping → Story points field",
    "epic_link_field": "Settings → Jira mapping → Epic Link field",
    "epic_name_field": "Settings → Jira mapping → Epic Name field",
    "link_type": "Settings → Jira mapping → Link type",
}

# Seed variable for each mapping value (used for seeding and drift warnings).
SEED_VARIABLES = {
    "issue_types.Epic": ("JIRA_ISSUE_TYPE_EPIC", "jira_issue_type_epic"),
    "issue_types.Story": ("JIRA_ISSUE_TYPE_STORY", "jira_issue_type_story"),
    "issue_types.Task": ("JIRA_ISSUE_TYPE_TASK", "jira_issue_type_task"),
    "issue_types.Spike": ("JIRA_ISSUE_TYPE_SPIKE", "jira_issue_type_spike"),
    "issue_types.Bug": ("JIRA_ISSUE_TYPE_BUG", "jira_issue_type_bug"),
    "issue_types.Sub-task": ("JIRA_ISSUE_TYPE_SUBTASK", "jira_issue_type_subtask"),
    "story_points_field": ("JIRA_STORY_POINTS_FIELD", "jira_story_points_field"),
    "epic_link_field": ("JIRA_EPIC_LINK_FIELD", "jira_epic_link_field"),
    "epic_name_field": ("JIRA_EPIC_NAME_FIELD", "jira_epic_name_field"),
    "link_type": ("JIRA_LINK_TYPE", "jira_link_type"),
}


class JiraMapping(BaseModel):
    model_config = ConfigDict(extra="forbid")

    issue_types: dict[str, str] = Field(description="Jira issue type name per kind: " + ", ".join(ISSUE_KINDS))
    story_points_field: str = Field("", description='Story points custom field, e.g. "customfield_10016"; empty = not written')
    epic_link_field: str = Field("", description="Data Center Epic Link custom field")
    epic_name_field: str = Field("", description="Data Center Epic Name custom field")
    link_type: str = Field("Blocks", min_length=1, description="Issue link type for dependencies")
    default_labels: list[str] = Field(default_factory=list, description="Labels added to every created issue")

    @field_validator("issue_types")
    @classmethod
    def _all_kinds(cls, value: dict[str, str]) -> dict[str, str]:
        missing = [k for k in ISSUE_KINDS if not (value.get(k) or "").strip()]
        unknown = sorted(set(value) - set(ISSUE_KINDS))
        problems = []
        if missing:
            problems.append(f"needs a non-empty name for: {', '.join(missing)}")
        if unknown:
            problems.append(f"unknown kinds: {', '.join(unknown)}")
        if problems:
            raise ValueError("; ".join(problems))
        return {k: value[k].strip() for k in ISSUE_KINDS}

    @field_validator("story_points_field", "epic_link_field", "epic_name_field")
    @classmethod
    def _field_id(cls, value: str) -> str:
        value = (value or "").strip()
        if value and not FIELD_ID.match(value):
            raise ValueError('must be empty or look like "customfield_10016"')
        return value

    @field_validator("link_type")
    @classmethod
    def _strip(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be empty")
        return value.strip()

    @field_validator("default_labels")
    @classmethod
    def _labels(cls, value: list[str]) -> list[str]:
        return list(dict.fromkeys(sanitize_label(v) for v in value if v.strip()))

    @classmethod
    def from_settings(cls, settings: Settings) -> JiraMapping:
        """The seed mapping (and the mapping used where no store exists, e.g. offline tools)."""
        return cls(
            issue_types=settings.jira_issue_types,
            story_points_field=settings.jira_story_points_field or "",
            epic_link_field=settings.jira_epic_link_field or "",
            epic_name_field=settings.jira_epic_name_field or "",
            link_type=settings.jira_link_type,
        )

    def value_at(self, path: str) -> Any:
        if path.startswith("issue_types."):
            return self.issue_types[path.split(".", 1)[1]]
        return getattr(self, path)
