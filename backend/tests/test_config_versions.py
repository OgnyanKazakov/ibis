"""Versioned settings: store, validation, diff, seeding and drift warnings."""

import logging
from pathlib import Path
from typing import Any

import pytest

from conftest import REPO_ROOT
from spec2backlog.config import load_settings
from spec2backlog.proposal.templates import TemplateError
from spec2backlog.versions.diff import as_text, line_diff
from spec2backlog.versions.mapping import JiraMapping
from spec2backlog.versions.seed import seed_config, warn_about_drift
from spec2backlog.versions.store import ConfigStore, ConfigTooLargeError, StaleConfigError, UnknownDocumentError
from spec2backlog.versions.validation import InvalidConfigError, validate_content

EPICS_PROMPT = (REPO_ROOT / "prompts" / "epics.md").read_text()
TICKETS_PROMPT = (REPO_ROOT / "prompts" / "tickets.md").read_text()
RULES = (REPO_ROOT / "rules" / "breakdown.md").read_text()


def mapping(**overrides: Any) -> dict[str, Any]:
    base = JiraMapping.from_settings(load_settings(llm_provider="fake")).model_dump()
    return base | overrides


def store(tmp_path: Path) -> ConfigStore:
    return ConfigStore(tmp_path / "db" / "app.db")


# --- Store -----------------------------------------------------------------------


def test_versions_number_from_one_and_newest_is_active(tmp_path: Path) -> None:
    s = store(tmp_path)
    assert s.active("rules") is None
    v1 = s.save("rules", base_version=0, author="seed", content="one")
    v2 = s.save("rules", base_version=1, author=" Dana ", content="two", note="tighter sizing")
    assert (v1.version, v2.version, v2.author, v2.note) == (1, 2, "Dana", "tighter sizing")
    assert s.active("rules") == v2
    assert [v.version for v in s.history("rules")] == [2, 1]
    assert s.active("prompt_epics") is None  # documents are independent


def test_two_architects_conflict(tmp_path: Path) -> None:
    s = store(tmp_path)
    s.save("rules", base_version=0, author="seed", content="v1")
    s.save("rules", base_version=1, author="Ana", content="v2")
    with pytest.raises(StaleConfigError) as stale:
        s.save("rules", base_version=1, author="Ben", content="also v2")
    assert (stale.value.current.version, stale.value.current.content) == (2, "v2")
    assert len(s.history("rules")) == 2


def test_concurrent_insert_is_reported_stale(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import sqlite3

    s = store(tmp_path)
    s.save("rules", base_version=0, author="seed", content="v1")
    # Simulate another process inserting version 2 between our check and our insert.
    with sqlite3.connect(s.path) as conn:
        conn.execute(
            "INSERT INTO config_versions VALUES ('rules', 2, '\"other\"', 'Other', NULL, '2026-12-01T00:00:00+00:00')"
        )
    with pytest.raises(StaleConfigError):
        s.save("rules", base_version=1, author="Me", content="mine")


def test_restore_creates_a_new_version_and_keeps_history(tmp_path: Path) -> None:
    s = store(tmp_path)
    for i in range(1, 6):
        s.save("prompt_tickets", base_version=i - 1, author="a", content=TICKETS_PROMPT + f"\n<!-- v{i} -->")
    restored = s.restore("prompt_tickets", 3, base_version=5, author="Lee")
    assert (restored.version, restored.author, restored.note) == (6, "Lee", "Restored version 3")
    assert restored.content == s.get("prompt_tickets", 3).content
    assert [v.version for v in s.history("prompt_tickets")] == [6, 5, 4, 3, 2, 1]
    assert s.get("prompt_tickets", 5).content.endswith("<!-- v5 -->")


def test_author_required_size_limit_and_unknown_document(tmp_path: Path) -> None:
    s = store(tmp_path)
    with pytest.raises(InvalidConfigError) as err:
        s.save("rules", base_version=0, author="  ", content="x")
    assert err.value.problems[0]["field"] == "author"
    with pytest.raises(ConfigTooLargeError):
        s.save("rules", base_version=0, author="a", content="x" * (201 * 1024))
    with pytest.raises(UnknownDocumentError):
        s.active("model")


def test_survives_reopen(tmp_path: Path) -> None:
    path = tmp_path / "app.db"
    ConfigStore(path).save("rules", base_version=0, author="Dana", content="kept")
    assert ConfigStore(path).require_active("rules").content == "kept"


# --- Validation -------------------------------------------------------------------


def test_shipped_prompts_and_rules_are_valid() -> None:
    assert validate_content("prompt_epics", EPICS_PROMPT) == EPICS_PROMPT
    assert validate_content("prompt_tickets", TICKETS_PROMPT) == TICKETS_PROMPT
    assert validate_content("rules", RULES) == RULES


@pytest.mark.parametrize(
    ("document", "content", "expected"),
    [
        ("prompt_epics", EPICS_PROMPT + "\n{{audience}}", "audience"),
        ("prompt_tickets", TICKETS_PROMPT.replace("{{epic}}", "the epic"), "{{epic}}"),
        ("prompt_epics", EPICS_PROMPT.replace("{{schema}}", ""), "{{schema}}"),
        ("prompt_epics", EPICS_PROMPT + "\n{{ broken", "malformed"),
        ("prompt_epics", EPICS_PROMPT + "\n{{epic}}", "epic"),  # only the tickets prompt may use it
        ("rules", "   ", "must not be empty"),
    ],
)
def test_invalid_text_documents(document: Any, content: str, expected: str) -> None:
    with pytest.raises(InvalidConfigError) as err:
        validate_content(document, content)
    assert expected in str(err.value)


def test_mapping_validation_names_fields() -> None:
    with pytest.raises(InvalidConfigError) as err:
        validate_content("jira_mapping", mapping(story_points_field="points", link_type=" "))
    fields = {p["field"] for p in err.value.problems}
    assert fields == {"story_points_field", "link_type"}
    with pytest.raises(InvalidConfigError) as err:
        validate_content("jira_mapping", mapping(issue_types={"Epic": "Epic"}))
    assert "Story" in str(err.value)


def test_mapping_normalized() -> None:
    out = validate_content("jira_mapping", mapping(default_labels=["spec 2 backlog", "x", "x", " "], story_points_field=" customfield_10016 "))
    assert out["default_labels"] == ["spec-2-backlog", "x"]
    assert out["story_points_field"] == "customfield_10016"


# --- Diff ---------------------------------------------------------------------------


def test_diff_one_added_line() -> None:
    assert line_diff("a\nb", "a\nnew\nb") == [
        {"op": "equal", "text": "a"},
        {"op": "add", "text": "new"},
        {"op": "equal", "text": "b"},
    ]


def test_diff_replaced_line_is_remove_then_add() -> None:
    assert line_diff("a\nold\nc", "a\nnew\nc")[1:3] == [{"op": "remove", "text": "old"}, {"op": "add", "text": "new"}]


def test_mapping_field_change_is_its_own_line() -> None:
    before, after = as_text(mapping()), as_text(mapping(link_type="Depends"))
    changed = [d for d in line_diff(before, after) if d["op"] != "equal"]
    assert changed == [
        {"op": "remove", "text": '  "link_type": "Blocks",'},
        {"op": "add", "text": '  "link_type": "Depends",'},
    ]


# --- Seeding and drift ------------------------------------------------------------


def test_first_start_seeds_four_documents(tmp_path: Path) -> None:
    s = store(tmp_path)
    settings = load_settings(llm_provider="fake", jira_issue_type_spike="Task")
    assert seed_config(s, settings) == ["rules", "prompt_epics", "prompt_tickets", "jira_mapping", "review_checks"]
    for v in s.summary():
        assert (v.version, v.author) == (1, "seed")
    assert s.require_active("jira_mapping").content["issue_types"]["Spike"] == "Task"
    assert s.require_active("rules").content == RULES
    assert seed_config(s, settings) == []  # no re-seed


def test_edited_file_after_seeding_changes_nothing(tmp_path: Path) -> None:
    root = tmp_path / "content"
    (root / "prompts").mkdir(parents=True)
    (root / "rules").mkdir()
    (root / "prompts" / "epics.md").write_text(EPICS_PROMPT)
    (root / "prompts" / "tickets.md").write_text(TICKETS_PROMPT)
    (root / "rules" / "breakdown.md").write_text("original rules")
    s = store(tmp_path)
    seed_config(s, load_settings(llm_provider="fake"), root)
    (root / "rules" / "breakdown.md").write_text("edited rules")
    seed_config(s, load_settings(llm_provider="fake"), root)
    assert s.require_active("rules").content == "original rules"


def test_missing_seed_file_fails_naming_it(tmp_path: Path) -> None:
    root = tmp_path / "content"
    (root / "rules").mkdir(parents=True)
    (root / "rules" / "breakdown.md").write_text("rules")
    (root / "prompts").mkdir()
    (root / "prompts" / "epics.md").write_text(EPICS_PROMPT)
    with pytest.raises(TemplateError, match=r"prompts/tickets\.md"):
        seed_config(store(tmp_path), load_settings(llm_provider="fake"), root)


def test_drift_warning_names_variable_without_secrets(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    s = store(tmp_path)
    seed_config(s, load_settings(llm_provider="fake"))
    restarted = load_settings(
        llm_provider="fake", jira_issue_type_spike="Task", jira_flavor="cloud", jira_api_token="tok-SECRET-123"
    )
    with caplog.at_level(logging.WARNING):
        messages = warn_about_drift(s, restarted)
    assert len(messages) == 1 and messages[0].startswith("JIRA_ISSUE_TYPE_SPIKE=Task differs")
    assert "Settings → Jira mapping" in messages[0]
    assert "tok-SECRET-123" not in caplog.text
    assert s.require_active("jira_mapping").content["issue_types"]["Spike"] == "Spike"  # mapping wins


def test_no_drift_warning_for_unset_variables(tmp_path: Path) -> None:
    s = store(tmp_path)
    seed_config(s, load_settings(llm_provider="fake"))
    s.save("jira_mapping", base_version=1, author="Dana", content=mapping(link_type="Depends"))
    assert warn_about_drift(s, load_settings(llm_provider="fake")) == []


def test_malformed_seed_variable_fails_naming_it(tmp_path: Path) -> None:
    from spec2backlog.config import ConfigError

    with pytest.raises(ConfigError) as err:
        seed_config(store(tmp_path), load_settings(llm_provider="fake", jira_story_points_field="points"))
    assert "JIRA_STORY_POINTS_FIELD" in str(err.value) and "customfield_10016" in str(err.value)


# --- Review checks -------------------------------------------------------------------


def test_review_checks_defaults_and_ranges(tmp_path: Path) -> None:
    s = store(tmp_path)
    seed_config(s, load_settings(llm_provider="fake"))
    assert s.require_active("review_checks").content == {"max_tickets_per_epic": 12, "near_duplicate_similarity": 0.85}
    for bad, field in (({"max_tickets_per_epic": 0, "near_duplicate_similarity": 0.85}, "max_tickets_per_epic"),
                       ({"max_tickets_per_epic": 12, "near_duplicate_similarity": 0.2}, "near_duplicate_similarity"),
                       ({"max_tickets_per_epic": 12, "near_duplicate_similarity": 0.85, "extra": 1}, "extra")):
        with pytest.raises(InvalidConfigError) as err:
            s.save("review_checks", base_version=1, author="Dana", content=bad)
        assert [p["field"] for p in err.value.problems] == [field]
    saved = s.save("review_checks", base_version=1, author="Dana", content={"max_tickets_per_epic": 8, "near_duplicate_similarity": 0.9})
    assert saved.version == 2 and saved.content["max_tickets_per_epic"] == 8


def test_existing_four_document_database_gains_only_review_checks(tmp_path: Path) -> None:
    import sqlite3

    s = store(tmp_path)
    seed_config(s, load_settings(llm_provider="fake"))
    with sqlite3.connect(s.path) as conn:  # as a milestone-4b database: no review_checks yet
        conn.execute("DELETE FROM config_versions WHERE document = 'review_checks'")
    s.save("rules", base_version=1, author="Dana", content="kept rules")
    assert seed_config(s, load_settings(llm_provider="fake")) == ["review_checks"]
    assert s.require_active("rules").content == "kept rules"
