import copy
import json
from typing import Any

import pytest
from pydantic import ValidationError

from conftest import FIXTURES
from spec2backlog.schema import Backlog, Epic, Subtask, Ticket


def ticket(local_id: str = "E1-T1", **overrides: Any) -> dict[str, Any]:
    data = {
        "local_id": local_id,
        "type": "Story",
        "summary": "Add login button",
        "description": "Context and what to build.",
        "acceptance_criteria": ["Given X, when Y, then Z"],
    }
    data.update(overrides)
    return data


def epic(local_id: str = "E1", **overrides: Any) -> dict[str, Any]:
    data = {
        "local_id": local_id,
        "summary": "Let users sign in",
        "goal": "Users can sign in.",
        "in_scope": ["Login"],
        "out_of_scope": ["SSO"],
        "acceptance_criteria": ["Users can sign in"],
    }
    data.update(overrides)
    return data


def backlog(*epics: dict[str, Any], open_questions: list[str] | None = None) -> dict[str, Any]:
    return {"project_key": "DEMO", "epics": list(epics), "open_questions": open_questions or []}


def error_locs(exc: ValidationError) -> list[tuple[Any, ...]]:
    return [e["loc"] for e in exc.errors()]


@pytest.fixture
def sample() -> dict[str, Any]:
    return json.loads((FIXTURES / "sample_backlog.json").read_text())


# --- Structure ---------------------------------------------------------------


def test_three_level_backlog_preserves_order() -> None:
    subtasks = [{"local_id": f"E1-T1-S{i}", "summary": f"Do step {i}", "description": "d"} for i in (1, 2)]
    result = Backlog.model_validate(
        backlog(epic(tickets=[ticket(subtasks=subtasks), ticket("E1-T2")]), epic("E2"))
    )
    assert [e.local_id for e in result.epics] == ["E1", "E2"]
    assert [t.local_id for t in result.epics[0].tickets] == ["E1-T1", "E1-T2"]
    assert [s.local_id for s in result.epics[0].tickets[0].subtasks] == ["E1-T1-S1", "E1-T1-S2"]


def test_empty_lists_allowed() -> None:
    result = Backlog.model_validate(backlog(epic(tickets=[ticket()])))
    assert result.epics[0].tickets[0].subtasks == []
    assert Backlog.model_validate(backlog(epic())).epics[0].tickets == []
    assert Backlog.model_validate(backlog()).epics == []


# --- Epic --------------------------------------------------------------------


def test_epic_summary_too_long() -> None:
    with pytest.raises(ValidationError) as exc:
        Epic.model_validate(epic(summary="x" * 121))
    assert ("summary",) in error_locs(exc.value)


def test_epic_summary_at_limit_ok() -> None:
    assert len(Epic.model_validate(epic(summary="x" * 120)).summary) == 120


def test_epic_missing_goal() -> None:
    data = epic()
    del data["goal"]
    with pytest.raises(ValidationError) as exc:
        Epic.model_validate(data)
    assert ("goal",) in error_locs(exc.value)


# --- Ticket ------------------------------------------------------------------


def test_unsupported_ticket_type_names_allowed_types() -> None:
    with pytest.raises(ValidationError) as exc:
        Ticket.model_validate(ticket(type="Initiative"))
    message = str(exc.value)
    assert all(t in message for t in ("Story", "Task", "Spike", "Bug"))


def test_ticket_without_acceptance_criteria() -> None:
    with pytest.raises(ValidationError) as exc:
        Ticket.model_validate(ticket(acceptance_criteria=[]))
    assert ("acceptance_criteria",) in error_locs(exc.value)


def test_non_fibonacci_estimate_rejected() -> None:
    with pytest.raises(ValidationError):
        Ticket.model_validate(ticket(estimate_points=4))


@pytest.mark.parametrize("points", [1, 2, 3, 5, 8])
def test_allowed_estimates(points: int) -> None:
    assert Ticket.model_validate(ticket(estimate_points=points)).estimate_points == points


def test_missing_estimate_allowed() -> None:
    assert Ticket.model_validate(ticket()).estimate_points is None


def test_ticket_summary_too_long() -> None:
    with pytest.raises(ValidationError) as exc:
        Ticket.model_validate(ticket(summary="y" * 121))
    assert ("summary",) in error_locs(exc.value)


# --- Sub-task ----------------------------------------------------------------


def test_valid_subtask() -> None:
    sub = Subtask.model_validate({"local_id": "E1-T1-S1", "summary": "Write migration", "description": "d"})
    assert sub.local_id == "E1-T1-S1"


def test_nested_subtasks_rejected() -> None:
    nested = {
        "local_id": "E1-T1-S1",
        "summary": "Parent step",
        "description": "d",
        "subtasks": [{"local_id": "E1-T1-S1-X", "summary": "Child", "description": "d"}],
    }
    with pytest.raises(ValidationError) as exc:
        Subtask.model_validate(nested)
    assert ("subtasks",) in error_locs(exc.value)


# --- Cross-backlog rules -----------------------------------------------------


def test_duplicate_local_id_across_epics() -> None:
    data = backlog(epic("E1", tickets=[ticket("E1-T1")]), epic("E2", tickets=[ticket("E1-T1")]))
    with pytest.raises(ValidationError, match="E1-T1"):
        Backlog.model_validate(data)


def test_duplicate_between_ticket_and_subtask() -> None:
    sub = {"local_id": "E1-T1", "summary": "Clash", "description": "d"}
    with pytest.raises(ValidationError, match="duplicate local_id"):
        Backlog.model_validate(backlog(epic(tickets=[ticket(subtasks=[sub])])))


def test_missing_dependency_does_not_block_validation() -> None:
    result = Backlog.model_validate(backlog(epic(tickets=[ticket(depends_on=["E9-T9"])])))
    assert result.epics[0].tickets[0].depends_on == ["E9-T9"]


def test_dependency_cycle_does_not_block_validation() -> None:
    data = backlog(epic(tickets=[ticket("E1-T1", depends_on=["E1-T2"]), ticket("E1-T2", depends_on=["E1-T1"])]))
    Backlog.model_validate(data)


def test_open_questions_round_trip_in_order() -> None:
    questions = ["Which OCR provider?", "Multi-page receipts?"]
    result = Backlog.model_validate(backlog(open_questions=questions))
    assert json.loads(result.model_dump_json())["open_questions"] == questions


# --- Fixture -----------------------------------------------------------------


def test_sample_backlog_is_valid_and_round_trips(sample: dict[str, Any]) -> None:
    result = Backlog.model_validate(sample)
    assert result.model_dump(mode="json") == sample
    assert len(result.epics) == 3
    assert any(t.subtasks for e in result.epics for t in e.tickets)
    assert result.open_questions


def test_unknown_fields_rejected(sample: dict[str, Any]) -> None:
    data = copy.deepcopy(sample)
    data["epics"][0]["tickets"][0]["priority"] = "High"
    with pytest.raises(ValidationError):
        Backlog.model_validate(data)
