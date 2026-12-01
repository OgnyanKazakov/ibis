import shutil
from pathlib import Path

import pytest

from conftest import REPO_ROOT
from spec2backlog.proposal.responses import EpicsResponse, TicketsResponse
from spec2backlog.proposal.templates import (
    FileTemplateSource,
    TemplateError,
    build_epics_messages,
    build_tickets_messages,
    render,
)
from spec2backlog.schema import EpicDraft

EPIC_KW = dict(goal="g", in_scope=[], out_of_scope=[], acceptance_criteria=[])
E1 = EpicDraft(local_id="E1", summary="Capture receipts", **EPIC_KW)
E2 = EpicDraft(local_id="E2", summary="Pre-fill fields", **EPIC_KW)
E3 = EpicDraft(local_id="E3", summary="Store receipts", **EPIC_KW)


@pytest.fixture
def content_root(tmp_path: Path) -> Path:
    """A writable copy of the shipped prompts and rules."""
    root = tmp_path / "content"
    shutil.copytree(REPO_ROOT / "prompts", root / "prompts")
    shutil.copytree(REPO_ROOT / "rules", root / "rules")
    return root


def epics_messages(root: Path, spec: str = "The spec.", extra: str | None = None) -> list:
    return build_epics_messages(
        FileTemplateSource(root), spec_text=spec, project_key="EXP", extra_instructions=extra, schema=EpicsResponse
    )


def tickets_messages(root: Path, spec: str = "The spec.") -> list:
    return build_tickets_messages(
        FileTemplateSource(root),
        spec_text=spec,
        project_key="EXP",
        extra_instructions=None,
        schema=TicketsResponse,
        epic=E2,
        other_epics=[E1, E3],
    )


# --- Files are read on every call -------------------------------------------


def test_edited_rule_takes_effect(content_root: Path) -> None:
    (content_root / "rules" / "breakdown.md").write_text("- Stories are at most 5 points")
    system = epics_messages(content_root)[0]["content"]
    assert "Stories are at most 5 points" in system


def test_missing_prompt_file(content_root: Path) -> None:
    (content_root / "prompts" / "tickets.md").unlink()
    with pytest.raises(TemplateError, match="tickets.md"):
        tickets_messages(content_root)


# --- Placeholders ------------------------------------------------------------


def test_all_placeholders_filled_and_spec_in_user_message(content_root: Path) -> None:
    system, user = tickets_messages(content_root, spec="UNIQUE-SPEC-TEXT")
    assert system["role"] == "system" and user["role"] == "user"
    assert "{{" not in system["content"]
    assert "UNIQUE-SPEC-TEXT" not in system["content"]
    assert "UNIQUE-SPEC-TEXT" in user["content"]


def test_unknown_placeholder(content_root: Path) -> None:
    path = content_root / "prompts" / "epics.md"
    path.write_text(path.read_text() + "\nWrite for {{audience}}.")
    with pytest.raises(TemplateError, match="audience"):
        epics_messages(content_root)


def test_pass2_placeholder_not_allowed_in_pass1(content_root: Path) -> None:
    path = content_root / "prompts" / "epics.md"
    path.write_text(path.read_text() + "\n{{epic}}")
    with pytest.raises(TemplateError, match="epic"):
        epics_messages(content_root)


def test_malformed_placeholder() -> None:
    with pytest.raises(TemplateError, match="malformed"):
        render("Hello {{ rules", {"rules": "r"}, source="t")


def test_spec_text_with_braces_is_not_expanded(content_root: Path) -> None:
    system, user = epics_messages(content_root, spec="Literal {{rules}} in the spec")
    assert "Literal {{rules}} in the spec" in user["content"]


def test_values_containing_braces_are_not_reexpanded() -> None:
    out = render("A {{rules}} B {{schema}}", {"rules": "{{schema}}", "schema": "S"}, source="t")
    assert out == "A {{schema}} B S"


def test_html_comments_stripped(content_root: Path) -> None:
    system = epics_messages(content_root)[0]["content"]
    assert "Apache License" not in system and "<!--" not in system


def test_extra_instructions_rendered(content_root: Path) -> None:
    system = epics_messages(content_root, extra="mobile only, skip backend")[0]["content"]
    assert "mobile only, skip backend" in system
    assert "(none)" in epics_messages(content_root, extra="  ")[0]["content"]


# --- Schema and epic context -------------------------------------------------


def test_schema_rendered_with_field_descriptions(content_root: Path) -> None:
    system = tickets_messages(content_root)[0]["content"]
    description = TicketsResponse.model_json_schema()["$defs"]["Ticket"]["properties"]["acceptance_criteria"][
        "description"
    ]
    assert description in system


def test_target_epic_and_other_epics(content_root: Path) -> None:
    system, user = tickets_messages(content_root)
    assert '"local_id": "E2"' in system["content"]
    assert "- E1: Capture receipts" in system["content"]
    assert "- E3: Store receipts" in system["content"]
    assert "epic E2" in user["content"]


# --- Shipped content ---------------------------------------------------------


@pytest.mark.parametrize("name", ["epics.md", "tickets.md"])
def test_shipped_prompt_guidance(name: str) -> None:
    text = (REPO_ROOT / "prompts" / name).read_text()
    assert "open_questions" in text and "Never invent requirements" in text
    assert "only** a JSON object" in text
    assert "{{rules}}" in text and "{{schema}}" in text
    assert "Atlassian" in text and "Apache License 2.0" in text


def test_notice_present() -> None:
    notice = (REPO_ROOT / "NOTICE").read_text()
    assert "atlassian-mcp-server" in notice and "Apache License" in notice


def test_seed_rules() -> None:
    rules = (REPO_ROOT / "rules" / "breakdown.md").read_text()
    assert "at most 8 story points" in rules
    assert "**Task:**" in rules and "**Spike:**" in rules and "**Sub-tasks:**" in rules
