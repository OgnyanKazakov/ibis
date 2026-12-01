from pathlib import Path
from typing import Any

import pytest

from spec2backlog.storage.drafts import DraftNotFoundError, DraftStore, StaleDraftError, title_from_spec
from spec2backlog.storage.runs import RunStore

HALF_EDITED: dict[str, Any] = {
    "project_key": "EXP",
    "epics": [
        {
            "local_id": "E1",
            "summary": "",
            "goal": "g",
            "in_scope": [],
            "out_of_scope": [],
            "acceptance_criteria": [],
            "tickets": [{"local_id": "E1-T1", "type": "Story", "summary": "", "acceptance_criteria": []}],
        }
    ],
    "open_questions": ["Which currency?"],
}


def save_args(**overrides: Any) -> dict[str, Any]:
    args: dict[str, Any] = {
        "title": "T",
        "spec_text": "spec",
        "project_key": "EXP",
        "extra_instructions": None,
        "step": "epics",
        "backlog": None,
    }
    return args | overrides


@pytest.mark.parametrize(
    ("spec", "title"),
    [
        ("# Expense approvals\n\nBody", "Expense approvals"),
        ("Intro line\n## Section", "Section"),
        ("\n\n  Plain first line  \nmore", "Plain first line"),
        ("", "Untitled draft"),
        ("x" * 200, "x" * 80),
    ],
)
def test_title_from_spec(spec: str, title: str) -> None:
    assert title_from_spec(spec) == title


def test_create_get_list(tmp_path: Path) -> None:
    store = DraftStore(tmp_path / "db" / "app.db")
    first = store.create(spec_text="# One", project_key="EXP")
    second = store.create(spec_text="# Two", project_key="EXP", extra_instructions="mobile only")
    assert (first.title, first.revision, first.step, first.backlog) == ("One", 1, "spec", None)
    assert store.get(second.id).extra_instructions == "mobile only"
    store.save(first.id, base_revision=1, **save_args(title="One"))
    assert [d.id for d in store.list()] == [first.id, second.id]


def test_revisions_and_stale_save(tmp_path: Path) -> None:
    store = DraftStore(tmp_path / "app.db")
    draft = store.create(spec_text="s", project_key="EXP")
    tab_a = store.save(draft.id, base_revision=1, **save_args(title="from A"))
    assert tab_a.revision == 2
    with pytest.raises(StaleDraftError) as stale:
        store.save(draft.id, base_revision=1, **save_args(title="from B"))
    assert stale.value.current.revision == 2 and stale.value.current.title == "from A"
    assert store.get(draft.id).title == "from A"


def test_incomplete_backlog_round_trips_unchanged(tmp_path: Path) -> None:
    store = DraftStore(tmp_path / "app.db")
    draft = store.create(spec_text="s", project_key="EXP")
    store.save(draft.id, base_revision=1, **save_args(backlog=HALF_EDITED, step="tickets"))
    assert store.get(draft.id).backlog == HALF_EDITED


def test_survives_reopen(tmp_path: Path) -> None:
    path = tmp_path / "app.db"
    draft = DraftStore(path).create(spec_text="# Keep me", project_key="EXP")
    DraftStore(path).save(draft.id, base_revision=1, **save_args(backlog=HALF_EDITED))
    reopened = DraftStore(path).get(draft.id)
    assert (reopened.revision, reopened.backlog) == (2, HALF_EDITED)


def test_unknown_and_delete_keeps_runs(tmp_path: Path) -> None:
    path = tmp_path / "app.db"
    store, runs = DraftStore(path), RunStore(path)
    draft = store.create(spec_text="s", project_key="EXP")
    runs.create_run(
        run_id="r1", label="s2b-00000001", project_key="EXP", flavor="cloud", backlog_json="{}", items=[],
        draft_id=draft.id,
    )
    assert [(r.id, r.status) for r in store.get(draft.id).runs] == [("r1", "pending")]
    store.delete(draft.id)
    with pytest.raises(DraftNotFoundError):
        store.get(draft.id)
    with pytest.raises(DraftNotFoundError):
        store.delete(draft.id)
    with pytest.raises(DraftNotFoundError):
        store.save("nope", base_revision=1, **save_args())
    assert runs.get_run("r1") is not None
