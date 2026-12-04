"""Two-pass proposal orchestration. Plain, deterministic Python around the model.

The model only proposes JSON. Retry, concurrency, ID numbering, open-question
merging and partial-failure handling all happen here.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterable, Sequence
from typing import Literal

from pydantic import BaseModel

from spec2backlog.config import LLMProvider, Settings
from spec2backlog.llm.base import ChatMessage, LLMClient, LLMValidationError, ModelUnavailableError, T
from spec2backlog.proposal.budget import check_budget
from spec2backlog.proposal.ids import normalize_tickets, renumber_backlog, renumber_epic_drafts
from spec2backlog.proposal.responses import EpicsResponse, TicketsResponse
from spec2backlog.proposal.templates import (
    TemplateSnapshot,
    TemplateSource,
    build_epics_messages,
    build_tickets_messages,
)
from spec2backlog.schema import Backlog, Epic, EpicDraft

RETRY_MESSAGE = (
    "Your previous response failed validation against the required JSON schema:\n{errors}\n\n"
    "Return the corrected JSON object only, keeping everything that was valid."
)


class ProposalInputError(ValueError):
    """The request itself is invalid (e.g. blank spec, unknown epic ID)."""


class ProposalVersions(BaseModel):
    """Settings versions a proposal used (None when prompts came from files, e.g. in tests)."""

    rules: int | None
    prompt: int | None


class EpicsProposal(BaseModel):
    project_key: str
    epics: list[EpicDraft]
    open_questions: list[str]
    versions: ProposalVersions | None = None
    model: str | None = None


class EpicFailure(BaseModel):
    epic_id: str
    kind: Literal["invalid_output", "model_unavailable"]
    message: str
    errors: list[str] = []


class TicketsProposal(BaseModel):
    backlog: Backlog
    failures: list[EpicFailure]
    versions: ProposalVersions | None = None
    model: str | None = None


def merge_questions(*groups: Iterable[str]) -> list[str]:
    """Merge in first-seen order; duplicates ignore case and surrounding whitespace."""
    seen: set[str] = set()
    merged: list[str] = []
    for group in groups:
        for question in group:
            text = question.strip()
            key = text.casefold()
            if text and key not in seen:
                seen.add(key)
                merged.append(text)
    return merged


def _require_text(value: str | None, field: str) -> str:
    if value is None or not value.strip():
        raise ProposalInputError(f"{field} must not be blank")
    return value


class ProposalService:
    def __init__(self, llm: LLMClient, settings: Settings, templates: TemplateSource) -> None:
        self.llm = llm
        self.settings = settings
        self.templates = templates

    @property
    def model_name(self) -> str:
        return self.settings.vllm_model or "" if self.settings.llm_provider is LLMProvider.VLLM else "fake"

    @staticmethod
    def _versions(snapshot: TemplateSnapshot, prompt_document: str) -> ProposalVersions:
        return ProposalVersions(rules=snapshot.version_of("rules"), prompt=snapshot.version_of(prompt_document))

    async def _call_with_retry(self, messages: list[ChatMessage], schema: type[T]) -> T:
        try:
            return await self.llm.complete_structured(messages, schema)
        except LLMValidationError as first:
            retry: list[ChatMessage] = [
                *messages,
                {"role": "assistant", "content": first.raw},
                {"role": "user", "content": RETRY_MESSAGE.format(errors="\n".join(f"- {e}" for e in first.errors))},
            ]
            return await self.llm.complete_structured(retry, schema)

    # --- Pass 1 -------------------------------------------------------------

    async def propose_epics(
        self, *, spec_text: str, project_key: str, extra_instructions: str | None = None
    ) -> EpicsProposal:
        _require_text(spec_text, "spec_text")
        _require_text(project_key, "project_key")
        snapshot = self.templates.snapshot()  # one consistent set of prompt/rules versions per request
        messages = build_epics_messages(
            snapshot,
            spec_text=spec_text,
            project_key=project_key,
            extra_instructions=extra_instructions,
            schema=EpicsResponse,
        )
        check_budget(messages, self.settings)
        response = await self._call_with_retry(messages, EpicsResponse)
        return EpicsProposal(
            project_key=project_key,
            epics=renumber_epic_drafts(response.epics),
            open_questions=merge_questions(response.open_questions),
            versions=self._versions(snapshot, "prompt_epics"),
            model=self.model_name,
        )

    # --- Pass 2 -------------------------------------------------------------

    async def propose_tickets(
        self,
        *,
        spec_text: str,
        backlog: Backlog,
        extra_instructions: str | None = None,
        epic_ids: Sequence[str] | None = None,
    ) -> TicketsProposal:
        _require_text(spec_text, "spec_text")
        known = [e.local_id for e in backlog.epics]
        if epic_ids is not None:
            unknown = sorted(set(epic_ids) - set(known))
            if unknown:
                raise ProposalInputError(f"unknown epic_ids: {', '.join(unknown)}")
        selected = set(known if epic_ids is None else epic_ids)
        targets = [e for e in backlog.epics if e.local_id in selected]

        # Build and budget-check every prompt before making any call, all from one snapshot.
        snapshot = self.templates.snapshot()
        prompts: dict[str, list[ChatMessage]] = {}
        for epic in targets:
            messages = build_tickets_messages(
                snapshot,
                spec_text=spec_text,
                project_key=backlog.project_key,
                extra_instructions=extra_instructions,
                schema=TicketsResponse,
                epic=epic,
                other_epics=[e for e in backlog.epics if e.local_id != epic.local_id],
            )
            check_budget(messages, self.settings)
            prompts[epic.local_id] = messages

        semaphore = asyncio.Semaphore(self.settings.llm_max_concurrency)

        async def run(epic_id: str) -> TicketsResponse:
            async with semaphore:
                return await self._call_with_retry(prompts[epic_id], TicketsResponse)

        results = await asyncio.gather(*(run(e.local_id) for e in targets), return_exceptions=True)
        by_epic = dict(zip((e.local_id for e in targets), results, strict=True))

        epics: list[Epic] = []
        failures: list[EpicFailure] = []
        new_questions: list[str] = []
        for epic in backlog.epics:
            if epic.local_id not in by_epic:
                epics.append(epic)
                continue
            result = by_epic[epic.local_id]
            if isinstance(result, TicketsResponse):
                # Temporary prefix keeps new IDs distinct from any existing ticket IDs
                # (e.g. a ticket the TL moved between epics); the final renumber cleans up.
                tickets = normalize_tickets(f"{epic.local_id}~new", result.tickets)
                epics.append(epic.model_copy(update={"tickets": tickets}))
                new_questions.extend(result.open_questions)
            elif isinstance(result, LLMValidationError):
                epics.append(epic.model_copy(update={"tickets": []}))
                failures.append(
                    EpicFailure(epic_id=epic.local_id, kind="invalid_output", message=str(result), errors=result.errors)
                )
            elif isinstance(result, ModelUnavailableError):
                epics.append(epic.model_copy(update={"tickets": []}))
                failures.append(EpicFailure(epic_id=epic.local_id, kind="model_unavailable", message=str(result)))
            else:
                raise result  # a bug, not a model problem: don't hide it

        renumbered, mapping = renumber_backlog(epics)
        for failure in failures:
            failure.epic_id = mapping[failure.epic_id]
        return TicketsProposal(
            backlog=Backlog(
                project_key=backlog.project_key,
                epics=renumbered,
                open_questions=merge_questions(backlog.open_questions, new_questions),
            ),
            failures=failures,
            versions=self._versions(snapshot, "prompt_tickets"),
            model=self.model_name,
        )
