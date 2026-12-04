import json
from typing import Any

import pytest
import respx

from conftest import FIXTURES
from jira_helpers import cloud_settings, dc_settings
from spec2backlog.jira.errors import JiraNotConfiguredError
from spec2backlog.jira.plan import RUN_LABEL, build_plan, dependency_link_body, substitute
from spec2backlog.jira.render import epic_description, sanitize_label, ticket_description
from spec2backlog.schema import Backlog, Epic, Ticket

SAMPLE = Backlog.model_validate(json.loads((FIXTURES / "sample_backlog.json").read_text()))


def mini_backlog(**ticket_overrides: Any) -> Backlog:
    epic = {"local_id": "E1", "summary": "Epic one", "goal": "g", "in_scope": [], "out_of_scope": [], "acceptance_criteria": []}
    tickets = [
        {"local_id": "E1-T1", "type": "Story", "summary": "First", "description": "d", "acceptance_criteria": ["a"]},
        {"local_id": "E1-T2", "type": "Spike", "summary": "Second", "description": "d", "acceptance_criteria": ["b"], **ticket_overrides},
    ]
    return Backlog(project_key="EXP", epics=[Epic.model_validate({**epic, "tickets": tickets})], open_questions=[])


# --- Rendering ---------------------------------------------------------------


def test_label_sanitized() -> None:
    assert sanitize_label(" mobile app ") == "mobile-app"


def test_epic_description_sections() -> None:
    text = epic_description(SAMPLE.epics[0], "s2b-abc")
    for heading in ("h3. Goal", "h3. In scope", "h3. Out of scope", "h3. Acceptance criteria"):
        assert heading in text
    assert "* Camera capture" in text and "run s2b-abc" in text


def test_ticket_description_has_criteria_list() -> None:
    ticket = Ticket.model_validate(
        {"local_id": "T", "type": "Story", "summary": "S", "description": "Ctx", "acceptance_criteria": ["one", "two"]}
    )
    text = ticket_description(ticket, "s2b-abc")
    assert text.startswith("Ctx") and "h3. Acceptance criteria\n* one\n* two" in text


# --- Plan --------------------------------------------------------------------


@respx.mock(assert_all_called=False)
def test_plan_order_and_no_network(respx_mock: respx.MockRouter) -> None:
    plan = build_plan(SAMPLE, cloud_settings())
    kinds = [s.kind for s in plan.steps]
    assert kinds == ["epic"] * 3 + ["ticket"] * 6 + ["subtask"] * 2 + ["link"] * 5
    assert [s.ordinal for s in plan.steps] == list(range(1, 17))
    assert respx_mock.calls.call_count == 0
    assert plan.skipped_links == []


def test_cloud_ticket_parent_placeholder() -> None:
    ticket_step = next(s for s in build_plan(SAMPLE, cloud_settings()).steps if s.local_id == "E2-T1")
    assert ticket_step.body["fields"]["parent"] == {"key": "${E2}"}
    assert RUN_LABEL in ticket_step.body["fields"]["labels"]


def test_dc_epic_link_and_epic_name() -> None:
    steps = build_plan(SAMPLE, dc_settings()).steps
    epic = steps[0].body["fields"]
    ticket = next(s for s in steps if s.kind == "ticket").body["fields"]
    assert epic["customfield_10011"] == epic["summary"]
    assert ticket["customfield_10014"] == "${E1}" and "parent" not in ticket


def test_dc_without_epic_link_field_fails_plan() -> None:
    with pytest.raises(JiraNotConfiguredError, match="Settings → Jira mapping → Epic Link field"):
        build_plan(SAMPLE, dc_settings(jira_epic_link_field=None))


def test_subtask_parent_is_ticket_on_both_flavors() -> None:
    for settings in (cloud_settings(), dc_settings()):
        sub = next(s for s in build_plan(SAMPLE, settings).steps if s.kind == "subtask")
        assert sub.body["fields"]["parent"] == {"key": "${E1-T1}"}
        assert sub.body["fields"]["issuetype"] == {"name": "Sub-task"}


def test_spike_mapped_to_task() -> None:
    plan = build_plan(mini_backlog(), cloud_settings(jira_issue_type_spike="Task"))
    assert plan.steps[2].body["fields"]["issuetype"] == {"name": "Task"}
    assert "Spike" not in plan.issue_types


def test_story_points_only_when_configured() -> None:
    sample_ticket = lambda s: next(st for st in build_plan(SAMPLE, s).steps if st.local_id == "E1-T1").body["fields"]  # noqa: E731
    assert "customfield_10016" not in sample_ticket(cloud_settings())
    assert sample_ticket(cloud_settings(jira_story_points_field="customfield_10016"))["customfield_10016"] == 5
    null_estimate = next(
        st for st in build_plan(SAMPLE, cloud_settings(jira_story_points_field="customfield_1")).steps if st.local_id == "E2-T2"
    )
    assert "customfield_1" not in null_estimate.body["fields"]


def test_labels_sanitized_in_plan() -> None:
    plan = build_plan(mini_backlog(labels=["mobile app"]), cloud_settings())
    assert plan.steps[2].body["fields"]["labels"] == ["mobile-app", RUN_LABEL]


def test_link_direction_blocker_blocks_dependent() -> None:
    plan = build_plan(mini_backlog(depends_on=["E1-T1"]), cloud_settings())
    link = plan.steps[-1]
    assert (link.kind, link.blocker, link.dependent) == ("link", "E1-T1", "E1-T2")
    assert link.body == dependency_link_body("Blocks", "${E1-T1}", "${E1-T2}")
    assert link.body["inwardIssue"] == {"key": "${E1-T1}"}  # inward = source = the blocker


def test_missing_and_self_dependencies_skipped() -> None:
    plan = build_plan(mini_backlog(depends_on=["E9-T9", "E1-T2", "E1-T1", "E1-T1"]), cloud_settings())
    assert [(s.depends_on, s.reason) for s in plan.skipped_links] == [
        ("E9-T9", "no such ticket in the backlog"),
        ("E1-T2", "depends on itself"),
    ]
    assert [s.kind for s in plan.steps].count("link") == 1


def test_substitute_keys_label_and_leaves_unknown() -> None:
    body = {"fields": {"parent": {"key": "${E1}"}, "labels": ["x", "${RUN_LABEL}"], "description": "use ${HOME} (run ${RUN_LABEL})"}}
    out = substitute(body, {"E1": "EXP-1"}, "s2b-123")
    assert out["fields"]["parent"] == {"key": "EXP-1"}
    assert out["fields"]["labels"] == ["x", "s2b-123"]
    assert out["fields"]["description"] == "use ${HOME} (run s2b-123)"
    assert body["fields"]["parent"] == {"key": "${E1}"}  # original untouched
