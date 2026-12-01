"""Prompt templates and breakdown rules: loading, rendering and message building.

Templates are read on every call, so edits apply to the next proposal without a
restart. ``TemplateSource`` is the seam where M4 swaps the files for versioned
content stored in SQLite.

Placeholders use ``{{name}}``. Rendering is a single pass, so values that
themselves contain ``{{...}}`` are never expanded. The spec text is never put
into a template: it travels in its own user message.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Literal, Protocol

from pydantic import BaseModel

from spec2backlog.llm.base import ChatMessage

PromptName = Literal["epics", "tickets"]

PLACEHOLDER = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")
HTML_COMMENT = re.compile(r"<!--.*?-->\s*", re.DOTALL)

# Repo root: backend/src/spec2backlog/proposal/templates.py -> parents[4]
DEFAULT_CONTENT_ROOT = Path(__file__).resolve().parents[4]


class TemplateError(Exception):
    """A prompt or rules file is missing or a template is malformed."""


class TemplateSource(Protocol):
    def prompt(self, name: PromptName) -> str: ...
    def rules(self) -> str: ...


class FileTemplateSource:
    """Reads ``prompts/<name>.md`` and ``rules/breakdown.md`` under ``root`` on every call."""

    def __init__(self, root: Path = DEFAULT_CONTENT_ROOT) -> None:
        self.root = root

    def _read(self, relative: str) -> str:
        path = self.root / relative
        try:
            return path.read_text(encoding="utf-8")
        except FileNotFoundError:
            raise TemplateError(f"Missing prompt file: {path}") from None

    def prompt(self, name: PromptName) -> str:
        return self._read(f"prompts/{name}.md")

    def rules(self) -> str:
        return self._read("rules/breakdown.md")


def render(template: str, values: Mapping[str, str], *, source: str) -> str:
    """Fill ``{{name}}`` placeholders. Unknown names and stray ``{{`` are errors."""
    template = HTML_COMMENT.sub("", template)  # attribution/editor notes are not sent
    unknown = sorted({m for m in PLACEHOLDER.findall(template) if m not in values})
    if unknown:
        raise TemplateError(f"{source}: unknown placeholder(s): {', '.join(unknown)}")
    if "{{" in PLACEHOLDER.sub("", template) or "}}" in PLACEHOLDER.sub("", template):
        raise TemplateError(f"{source}: malformed placeholder (unmatched '{{{{' or '}}}}')")
    return PLACEHOLDER.sub(lambda m: values[m.group(1)], template).strip()


def render_schema(schema: type[BaseModel]) -> str:
    return json.dumps(schema.model_json_schema(), indent=2)


def _spec_message(spec_text: str, task: str) -> ChatMessage:
    return {"role": "user", "content": f"<spec>\n{spec_text}\n</spec>\n\n{task}"}


def _extra(extra_instructions: str | None) -> str:
    return extra_instructions.strip() if extra_instructions and extra_instructions.strip() else "(none)"


def build_epics_messages(
    source: TemplateSource,
    *,
    spec_text: str,
    project_key: str,
    extra_instructions: str | None,
    schema: type[BaseModel],
) -> list[ChatMessage]:
    system = render(
        source.prompt("epics"),
        {"rules": source.rules().strip(), "schema": render_schema(schema), "extra_instructions": _extra(extra_instructions)},
        source="prompts/epics.md",
    )
    task = f"Propose the epics for Jira project {project_key}. Return only the JSON object."
    return [{"role": "system", "content": system}, _spec_message(spec_text, task)]


def format_epic(epic: BaseModel) -> str:
    return json.dumps(epic.model_dump(mode="json", exclude={"tickets"}), indent=2, ensure_ascii=False)


def format_other_epics(epics: Sequence[BaseModel]) -> str:
    if not epics:
        return "(none)"
    return "\n".join(f"- {e.local_id}: {e.summary}" for e in epics)  # type: ignore[attr-defined]


def build_tickets_messages(
    source: TemplateSource,
    *,
    spec_text: str,
    project_key: str,
    extra_instructions: str | None,
    schema: type[BaseModel],
    epic: BaseModel,
    other_epics: Sequence[BaseModel],
) -> list[ChatMessage]:
    system = render(
        source.prompt("tickets"),
        {
            "rules": source.rules().strip(),
            "schema": render_schema(schema),
            "extra_instructions": _extra(extra_instructions),
            "epic": format_epic(epic),
            "other_epics": format_other_epics(other_epics),
        },
        source="prompts/tickets.md",
    )
    task = (
        f"Propose the tickets (with sub-tasks) for epic {epic.local_id} "  # type: ignore[attr-defined]
        f"in Jira project {project_key}. Return only the JSON object."
    )
    return [{"role": "system", "content": system}, _spec_message(spec_text, task)]
