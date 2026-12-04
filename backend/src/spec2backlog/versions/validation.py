"""Validation of settings documents before a version is saved.

A prompt must render with the placeholders its pass provides and contain the
required ones, so a broken prompt can never become the active version.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import ValidationError

from spec2backlog.proposal.templates import HTML_COMMENT, PLACEHOLDER, TemplateError, render
from spec2backlog.versions.mapping import JiraMapping
from spec2backlog.versions.review_checks import ReviewChecks

Document = Literal["rules", "prompt_epics", "prompt_tickets", "jira_mapping", "review_checks"]
DOCUMENTS: tuple[Document, ...] = ("rules", "prompt_epics", "prompt_tickets", "jira_mapping", "review_checks")
STRUCTURED = {"jira_mapping": JiraMapping, "review_checks": ReviewChecks}

PLACEHOLDERS: dict[str, dict[str, bool]] = {
    # name -> required
    "prompt_epics": {"rules": True, "schema": True, "extra_instructions": False},
    "prompt_tickets": {"rules": True, "schema": True, "extra_instructions": False, "epic": True, "other_epics": False},
}


class InvalidConfigError(ValueError):
    def __init__(self, problems: list[dict[str, str]]) -> None:
        super().__init__("; ".join(f"{p['field']}: {p['message']}" for p in problems))
        self.problems = problems


def _text(document: str, content: Any) -> str:
    if not isinstance(content, str):
        raise InvalidConfigError([{"field": "content", "message": f"{document} must be text"}])
    return content


def validate_content(document: Document, content: Any) -> Any:
    """Return the normalized content, or raise InvalidConfigError listing every problem."""
    if document in STRUCTURED:
        if not isinstance(content, dict):
            raise InvalidConfigError([{"field": "content", "message": f"{document} must be an object"}])
        try:
            return STRUCTURED[document].model_validate(content).model_dump()
        except ValidationError as exc:
            raise InvalidConfigError(
                [
                    {"field": ".".join(str(p) for p in err["loc"]) or "content", "message": err["msg"].removeprefix("Value error, ")}
                    for err in exc.errors(include_url=False)
                ]
            ) from None

    text = _text(document, content)
    if document == "rules":
        if not text.strip():
            raise InvalidConfigError([{"field": "content", "message": "the breakdown rules must not be empty"}])
        return text

    allowed = PLACEHOLDERS[document]
    stripped = HTML_COMMENT.sub("", text)
    problems: list[dict[str, str]] = []
    if not stripped.strip():
        problems.append({"field": "content", "message": "the prompt must not be empty"})
    try:
        render(text, {name: "x" for name in allowed}, source=document)
    except TemplateError as exc:
        problems.append({"field": "content", "message": str(exc).removeprefix(f"{document}: ")})
    used = set(PLACEHOLDER.findall(stripped))
    for name, required in allowed.items():
        if required and name not in used:
            problems.append({"field": "content", "message": f"required placeholder {{{{{name}}}}} is missing"})
    if problems:
        raise InvalidConfigError(problems)
    return text
