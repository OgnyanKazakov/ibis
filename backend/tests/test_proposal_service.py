from typing import Any

import pytest

from conftest import FIXTURES, REPO_ROOT
from fakes import RoutingFakeLLM, epic_draft, ticket, tickets_response
from spec2backlog.config import Settings, load_settings
from spec2backlog.llm import FakeLLMClient, LLMValidationError, ModelUnavailableError
from spec2backlog.proposal.budget import ContextBudgetError
from spec2backlog.proposal.service import ProposalInputError, ProposalService, merge_questions
from spec2backlog.proposal.templates import FileTemplateSource
from spec2backlog.schema import Backlog, Epic

SPEC = (FIXTURES / "sample_prd.md").read_text()
TEMPLATES = FileTemplateSource(REPO_ROOT)


def service(llm: Any, settings: Settings | None = None) -> ProposalService:
    return ProposalService(llm, settings or load_settings(llm_provider="fake"), TEMPLATES)


def epics_response(n: int, questions: list[str] | None = None) -> dict[str, Any]:
    return {"epics": [epic_draft(i) for i in range(1, n + 1)], "open_questions": questions or []}


def backlog_with(n: int, **epic_tickets: list[dict[str, Any]]) -> Backlog:
    epics = [Epic.model_validate({**epic_draft(i), "tickets": epic_tickets.get(f"E{i}", [])}) for i in range(1, n + 1)]
    return Backlog(project_key="EXP", epics=epics, open_questions=[])


# --- Pass 1 ------------------------------------------------------------------


async def test_blank_spec_rejected_without_call() -> None:
    llm = FakeLLMClient()
    with pytest.raises(ProposalInputError, match="spec_text"):
        await service(llm).propose_epics(spec_text="   \n ", project_key="EXP")
    assert llm.calls == []


async def test_missing_project_key_rejected() -> None:
    with pytest.raises(ProposalInputError, match="project_key"):
        await service(FakeLLMClient()).propose_epics(spec_text=SPEC, project_key="")


async def test_epics_proposed() -> None:
    llm = FakeLLMClient([epics_response(3, ["Which OCR provider?", "HEIC support?"])])
    result = await service(llm).propose_epics(spec_text=SPEC, project_key="EXP")
    assert [e.local_id for e in result.epics] == ["E1", "E2", "E3"]
    assert result.open_questions == ["Which OCR provider?", "HEIC support?"]
    assert not hasattr(result.epics[0], "tickets")
    assert llm.calls[0].messages[1]["content"].startswith("<spec>")


async def test_too_many_epics_twice_fails() -> None:
    llm = FakeLLMClient([epics_response(9), epics_response(9)])
    with pytest.raises(LLMValidationError, match="at most 8"):
        await service(llm).propose_epics(spec_text=SPEC, project_key="EXP")
    assert len(llm.calls) == 2


async def test_extra_instructions_reach_model() -> None:
    llm = FakeLLMClient([epics_response(2)])
    await service(llm).propose_epics(spec_text=SPEC, project_key="EXP", extra_instructions="mobile only, skip backend")
    assert "mobile only, skip backend" in llm.calls[0].messages[0]["content"]


async def test_invalid_then_valid_retry_carries_error() -> None:
    bad = epics_response(2)
    bad["epics"][0]["summary"] = "x" * 130
    llm = FakeLLMClient([bad, epics_response(2)])
    result = await service(llm).propose_epics(spec_text=SPEC, project_key="EXP")
    assert len(result.epics) == 2
    retry = llm.calls[1].messages
    assert retry[-2]["role"] == "assistant"
    assert "epics.0.summary" in retry[-1]["content"] and "120" in retry[-1]["content"]


async def test_invalid_twice_exactly_two_calls() -> None:
    llm = FakeLLMClient(["not json", "still not json"])
    with pytest.raises(LLMValidationError) as exc:
        await service(llm).propose_epics(spec_text=SPEC, project_key="EXP")
    assert exc.value.raw == "still not json"
    assert len(llm.calls) == 2


async def test_model_unavailable_not_retried() -> None:
    class Down:
        calls = 0

        async def complete_structured(self, messages, schema):  # type: ignore[no-untyped-def]
            Down.calls += 1
            raise ModelUnavailableError("Cannot reach vLLM")

    with pytest.raises(ModelUnavailableError):
        await service(Down()).propose_epics(spec_text=SPEC, project_key="EXP")
    assert Down.calls == 1


async def test_oversized_spec_rejected_before_call() -> None:
    llm = FakeLLMClient()
    settings = load_settings(llm_provider="fake", vllm_max_context_tokens=8192, llm_max_output_tokens=4096)
    with pytest.raises(ContextBudgetError):
        await service(llm, settings).propose_epics(spec_text=SPEC * 20, project_key="EXP")
    assert llm.calls == []


# --- Pass 2 ------------------------------------------------------------------


async def test_edited_epics_respected() -> None:
    edited = backlog_with(3)
    edited.epics[1].summary = "Renamed by TL"
    edited.epics.pop(0)  # TL deleted E1; remaining E2, E3
    llm = RoutingFakeLLM({"E2": [tickets_response(ticket("t1"))], "E3": [tickets_response(ticket("t1"))]})
    result = await service(llm).propose_tickets(spec_text=SPEC, backlog=edited)
    assert len(llm.calls) == 2
    e2_call = next(c for c in llm.calls if "for epic E2" in c.messages[1]["content"])
    assert "Renamed by TL" in e2_call.messages[0]["content"]
    assert [e.local_id for e in result.backlog.epics] == ["E1", "E2"]  # renumbered after deletion
    assert result.backlog.epics[0].summary == "Renamed by TL"


async def test_other_epics_listed_as_context() -> None:
    llm = RoutingFakeLLM({f"E{i}": [tickets_response()] for i in (1, 2, 3)})
    await service(llm).propose_tickets(spec_text=SPEC, backlog=backlog_with(3))
    e2_system = next(c for c in llm.calls if "for epic E2" in c.messages[1]["content"]).messages[0]["content"]
    assert "- E1: Deliver outcome 1" in e2_system and "- E3: Deliver outcome 3" in e2_system
    assert "- E2:" not in e2_system


async def test_concurrency_limit_honoured() -> None:
    llm = RoutingFakeLLM({f"E{i}": [tickets_response(ticket("t"))] for i in range(1, 7)}, delay=0.02)
    settings = load_settings(llm_provider="fake", llm_max_concurrency=2)
    result = await service(llm, settings).propose_tickets(spec_text=SPEC, backlog=backlog_with(6))
    assert llm.peak == 2
    assert all(len(e.tickets) == 1 for e in result.backlog.epics)


async def test_one_epic_fails_others_kept() -> None:
    llm = RoutingFakeLLM(
        {
            "E1": [tickets_response(ticket("a"), ticket("b", depends_on=["a"]))],
            "E2": ["bad", "bad again"],
            "E3": [tickets_response(ticket("c"))],
        }
    )
    result = await service(llm).propose_tickets(spec_text=SPEC, backlog=backlog_with(3))
    e1, e2, e3 = result.backlog.epics
    assert [t.local_id for t in e1.tickets] == ["E1-T1", "E1-T2"]
    assert e1.tickets[1].depends_on == ["E1-T1"]
    assert e2.tickets == [] and len(e3.tickets) == 1
    assert [(f.epic_id, f.kind) for f in result.failures] == [("E2", "invalid_output")]
    assert result.failures[0].errors
    assert llm.calls_by_epic["E2"] == 2


async def test_unavailable_epic_reported() -> None:
    llm = RoutingFakeLLM({"E1": [tickets_response()], "E2": [ModelUnavailableError("timeout")]})
    result = await service(llm).propose_tickets(spec_text=SPEC, backlog=backlog_with(2))
    assert [(f.epic_id, f.kind) for f in result.failures] == [("E2", "model_unavailable")]
    assert llm.calls_by_epic["E2"] == 1


async def test_regenerate_single_epic() -> None:
    existing = backlog_with(3, E1=[ticket("E1-T1", "Keep me")], E3=[ticket("E3-T1", "Keep me too")])
    llm = RoutingFakeLLM({"E2": [tickets_response(ticket("n"))]})
    result = await service(llm).propose_tickets(spec_text=SPEC, backlog=existing, epic_ids=["E2"])
    assert len(llm.calls) == 1
    e1, e2, e3 = result.backlog.epics
    assert e1.tickets == existing.epics[0].tickets and e3.tickets == existing.epics[2].tickets
    assert [t.local_id for t in e2.tickets] == ["E2-T1"]


async def test_regenerate_when_ticket_ids_collide() -> None:
    # TL moved ticket "E2-T1" into E1 and depends on it from E3; regenerating E2 must not collide.
    existing = backlog_with(3, E1=[ticket("E2-T1", "Moved")], E3=[ticket("E3-T1", depends_on=["E2-T1"])])
    llm = RoutingFakeLLM({"E2": [tickets_response(ticket("n"))]})
    result = await service(llm).propose_tickets(spec_text=SPEC, backlog=existing, epic_ids=["E2"])
    e1, e2, e3 = result.backlog.epics
    assert e1.tickets[0].local_id == "E1-T1" and e2.tickets[0].local_id == "E2-T1"
    assert e3.tickets[0].depends_on == ["E1-T1"]  # still points at the moved ticket


async def test_unknown_epic_id_rejected() -> None:
    with pytest.raises(ProposalInputError, match="E9"):
        await service(RoutingFakeLLM({})).propose_tickets(spec_text=SPEC, backlog=backlog_with(2), epic_ids=["E9"])


async def test_pass2_budget_checked_before_any_call() -> None:
    llm = RoutingFakeLLM({})
    settings = load_settings(llm_provider="fake", vllm_max_context_tokens=8192, llm_max_output_tokens=4096)
    with pytest.raises(ContextBudgetError):
        await service(llm, settings).propose_tickets(spec_text=SPEC * 20, backlog=backlog_with(2))
    assert llm.calls == []


async def test_open_questions_merged_across_passes() -> None:
    backlog = backlog_with(1)
    backlog.open_questions = ["Which OCR provider?"]
    llm = RoutingFakeLLM({"E1": [tickets_response(questions=["which OCR provider? ", "Support HEIC?"])]})
    result = await service(llm).propose_tickets(spec_text=SPEC, backlog=backlog)
    assert result.backlog.open_questions == ["Which OCR provider?", "Support HEIC?"]


def test_merge_questions_ignores_blank_and_case() -> None:
    assert merge_questions(["A?", " "], ["a? ", "B?"]) == ["A?", "B?"]
