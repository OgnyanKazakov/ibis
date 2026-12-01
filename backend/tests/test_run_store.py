from pathlib import Path

from spec2backlog.storage.runs import ItemRecord, RunStore


def new_store(tmp_path: Path) -> RunStore:
    return RunStore(tmp_path / "nested" / "dir" / "runs.db")


def seed(store: RunStore) -> None:
    store.create_run(
        run_id="r1",
        label="s2b-0000abcd",
        project_key="EXP",
        flavor="cloud",
        backlog_json="{}",
        items=[
            ItemRecord(1, "E1", "epic", "planned"),
            ItemRecord(2, "E1-T1", "ticket", "planned"),
            ItemRecord(3, "E1-T2", "ticket", "planned"),
            ItemRecord(4, "E1-T2>E9", "link", "skipped", error="no such ticket in the backlog"),
        ],
    )


def test_creates_parent_directory(tmp_path: Path) -> None:
    store = new_store(tmp_path)
    assert store.path.exists()


def test_create_and_read(tmp_path: Path) -> None:
    store = new_store(tmp_path)
    seed(store)
    run = store.get_run("r1")
    assert run is not None
    assert (run.status, run.label, run.project_key) == ("pending", "s2b-0000abcd", "EXP")
    assert [(i.ordinal, i.local_id, i.state) for i in run.items] == [
        (1, "E1", "planned"),
        (2, "E1-T1", "planned"),
        (3, "E1-T2", "planned"),
        (4, "E1-T2>E9", "skipped"),
    ]
    assert store.get_run("nope") is None


def test_keys_recorded_and_survive_reopen(tmp_path: Path) -> None:
    store = new_store(tmp_path)
    seed(store)
    store.set_status("r1", "running")
    store.mark_item("r1", 1, "in_progress")
    store.mark_item("r1", 1, "created", jira_key="EXP-1")
    store.mark_item("r1", 2, "created", jira_key="EXP-2")
    store.mark_item("r1", 3, "failed", error="HTTP 400")

    reopened = RunStore(store.path)  # simulates a service restart
    assert reopened.reset_running() == 1
    run = reopened.get_run("r1")
    assert run is not None and run.status == "partial" and "resume" in (run.error or "")
    assert [(i.state, i.jira_key) for i in run.items[:3]] == [("created", "EXP-1"), ("created", "EXP-2"), ("failed", None)]
    assert run.items[2].error == "HTTP 400"


def test_marking_keeps_existing_key(tmp_path: Path) -> None:
    store = new_store(tmp_path)
    seed(store)
    store.mark_item("r1", 1, "created", jira_key="EXP-1")
    store.mark_item("r1", 1, "created")
    run = store.get_run("r1")
    assert run is not None and run.items[0].jira_key == "EXP-1"
