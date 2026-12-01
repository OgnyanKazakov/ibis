import json
from typing import Any

import pytest
from pydantic import ValidationError

from conftest import FIXTURES
from spec2backlog.proposal.responses import EpicsResponse, TicketsResponse
from spec2backlog.schema import Epic, Ticket


def epic_drafts(n: int) -> list[dict[str, Any]]:
    return [
        {"local_id": f"E{i}", "summary": f"Epic {i}", "goal": "g", "in_scope": [], "out_of_scope": [], "acceptance_criteria": []}
        for i in range(1, n + 1)
    ]


@pytest.mark.parametrize("n", [1, 9])
def test_epic_count_bounds(n: int) -> None:
    with pytest.raises(ValidationError):
        EpicsResponse.model_validate({"epics": epic_drafts(n), "open_questions": []})


@pytest.mark.parametrize("n", [2, 8])
def test_epic_count_limits_ok(n: int) -> None:
    assert len(EpicsResponse.model_validate({"epics": epic_drafts(n), "open_questions": []}).epics) == n


def test_epic_drafts_reject_tickets() -> None:
    drafts = epic_drafts(2)
    drafts[0]["tickets"] = []
    with pytest.raises(ValidationError):
        EpicsResponse.model_validate({"epics": drafts, "open_questions": []})


def test_field_descriptions_carry_over() -> None:
    defs = EpicsResponse.model_json_schema()["$defs"]
    assert defs["EpicDraft"]["properties"]["goal"]["description"] == Epic.model_fields["goal"].description
    tdefs = TicketsResponse.model_json_schema()["$defs"]
    assert tdefs["Ticket"]["properties"]["type"]["description"] == Ticket.model_fields["type"].description
    assert EpicsResponse.model_json_schema()["properties"]["epics"]["maxItems"] == 8


def test_sample_tickets_fit_tickets_response() -> None:
    sample = json.loads((FIXTURES / "sample_backlog.json").read_text())
    resp = TicketsResponse.model_validate({"tickets": sample["epics"][0]["tickets"], "open_questions": []})
    assert resp.tickets[0].subtasks
