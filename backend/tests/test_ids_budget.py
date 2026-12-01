import pytest

from fakes import epic_draft, ticket
from spec2backlog.config import load_settings
from spec2backlog.proposal.budget import ContextBudgetError, check_budget, estimate_tokens
from spec2backlog.proposal.ids import normalize_tickets, renumber_backlog, renumber_epic_drafts
from spec2backlog.schema import Epic, EpicDraft, Ticket


def test_model_ids_normalized_and_deps_remapped() -> None:
    tickets = [
        Ticket.model_validate(ticket("a", subtasks=[{"local_id": "x", "summary": "Step", "description": "d"}])),
        Ticket.model_validate(ticket("b", depends_on=["a"])),
    ]
    out = normalize_tickets("E2", tickets)
    assert [t.local_id for t in out] == ["E2-T1", "E2-T2"]
    assert out[1].depends_on == ["E2-T1"]
    assert out[0].subtasks[0].local_id == "E2-T1-S1"


def test_unresolvable_dependency_kept() -> None:
    out = normalize_tickets("E1", [Ticket.model_validate(ticket("t", depends_on=["X-99"]))])
    assert out[0].depends_on == ["X-99"]


def test_epic_drafts_renumbered_in_order() -> None:
    drafts = [EpicDraft.model_validate(epic_draft(i)) for i in (7, 3)]
    assert [e.local_id for e in renumber_epic_drafts(drafts)] == ["E1", "E2"]


def test_backlog_renumber_remaps_cross_epic_deps() -> None:
    e1 = Epic.model_validate({**epic_draft(1), "tickets": [ticket("E1-T1")]})
    e3 = Epic.model_validate({**epic_draft(3), "tickets": [ticket("E3-T1", depends_on=["E1-T1", "ZZ"])]})
    epics, mapping = renumber_backlog([e1, e3])
    assert [e.local_id for e in epics] == ["E1", "E2"]
    assert epics[1].tickets[0].local_id == "E2-T1"
    assert epics[1].tickets[0].depends_on == ["E1-T1", "ZZ"]
    assert mapping["E3"] == "E2"


def test_budget_rejects_oversized_prompt() -> None:
    settings = load_settings(llm_provider="fake", vllm_max_context_tokens=10000, llm_max_output_tokens=2000)
    messages = [{"role": "user", "content": "x" * 40000}]
    with pytest.raises(ContextBudgetError) as exc:
        check_budget(messages, settings)  # type: ignore[arg-type]
    assert exc.value.estimate == estimate_tokens(messages)  # type: ignore[arg-type]
    assert "10000" in str(exc.value) and str(exc.value.estimate) in str(exc.value)


def test_budget_accepts_fitting_prompt() -> None:
    settings = load_settings(llm_provider="fake")
    check_budget([{"role": "user", "content": "short spec"}], settings)  # type: ignore[list-item]
