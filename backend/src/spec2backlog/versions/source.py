"""Prompts and rules from the active Settings versions."""

from __future__ import annotations

from spec2backlog.proposal.templates import PromptName, TemplateSnapshot
from spec2backlog.versions.store import ConfigStore

DOCUMENTS = ("rules", "prompt_epics", "prompt_tickets")


class StoredTemplateSource:
    """Reads the active versions on every snapshot, so a save applies to the next proposal."""

    def __init__(self, store: ConfigStore) -> None:
        self.store = store

    def snapshot(self) -> TemplateSnapshot:
        active = self.store.active_many(DOCUMENTS)  # one transaction: a consistent set
        return TemplateSnapshot(
            rules_text=active["rules"].content,
            prompts={"epics": active["prompt_epics"].content, "tickets": active["prompt_tickets"].content},
            versions={doc: v.version for doc, v in active.items()},
        )

    def prompt(self, name: PromptName) -> str:
        return self.snapshot().prompt(name)

    def rules(self) -> str:
        return self.snapshot().rules()
