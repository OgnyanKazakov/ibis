"""Seeding version 1 of each settings document, and warning about .env drift."""

from __future__ import annotations

import logging
from pathlib import Path

from spec2backlog.config import ConfigError, Settings
from spec2backlog.proposal.templates import DEFAULT_CONTENT_ROOT, FileTemplateSource
from spec2backlog.versions.mapping import SEED_VARIABLES, JiraMapping
from spec2backlog.versions.review_checks import ReviewChecks
from spec2backlog.versions.store import ConfigStore
from spec2backlog.versions.validation import InvalidConfigError

log = logging.getLogger(__name__)


def seed_config(store: ConfigStore, settings: Settings, content_root: Path | None = None) -> list[str]:
    """Create version 1 of every document that has none. Returns the documents seeded.

    Seed files come from ``content_root``, else SEED_CONTENT_DIR, else the source
    checkout. A missing seed file raises TemplateError naming it (only when needed).
    """
    files = FileTemplateSource(content_root or settings.seed_content_dir or DEFAULT_CONTENT_ROOT)
    seeded = []
    sources = {
        "rules": (files.rules, "Seeded from rules/breakdown.md"),
        "prompt_epics": (lambda: files.prompt("epics"), "Seeded from prompts/epics.md"),
        "prompt_tickets": (lambda: files.prompt("tickets"), "Seeded from prompts/tickets.md"),
        "jira_mapping": (lambda: _seed_mapping(settings), "Seeded from .env (JIRA_* settings)"),
        "review_checks": (lambda: ReviewChecks().model_dump(), "Seeded with the built-in defaults"),
    }
    for document, (load, note) in sources.items():
        if store.active(document) is None and store.seed(document, load(), note):
            seeded.append(document)
    return seeded


def _seed_mapping(settings: Settings) -> dict[str, object]:
    """The mapping from .env, or a ConfigError naming the variables that are malformed."""
    from pydantic import ValidationError

    try:
        return JiraMapping.from_settings(settings).model_dump()
    except (ValidationError, InvalidConfigError) as exc:
        bad = []
        errors = exc.errors(include_url=False) if isinstance(exc, ValidationError) else []
        for err in errors:
            path = ".".join(str(p) for p in err["loc"])
            variables = [v for p, (v, _) in SEED_VARIABLES.items() if p == path or p.startswith(path + ".")]
            message = str(err["msg"]).removeprefix("Value error, ")
            bad.append(f"{' / '.join(variables) or path}: {message}")
        raise ConfigError(bad or [str(exc)]) from None


def mapping_drift(settings: Settings, mapping: JiraMapping) -> list[str]:
    """Explicitly set mapping variables whose value differs from the active mapping."""
    explicitly_set = settings.model_fields_set
    messages = []
    for path, (variable, field) in SEED_VARIABLES.items():
        if field not in explicitly_set:
            continue
        env_value = getattr(settings, field) or ""
        active = mapping.value_at(path) or ""
        if env_value != active:
            label = path.split(".", 1)[-1]
            messages.append(
                f'{variable}={env_value} differs from the active Jira mapping ({label}: "{active}"); '
                "the variable only seeds version 1, so change it in Settings → Jira mapping."
            )
    return messages


def warn_about_drift(store: ConfigStore, settings: Settings) -> list[str]:
    active = store.active("jira_mapping")
    if active is None:
        return []
    messages = mapping_drift(settings, JiraMapping.model_validate(active.content))
    for message in messages:
        log.warning(message)
    return messages
