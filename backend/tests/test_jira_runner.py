import json
from pathlib import Path

import pytest
import respx

from conftest import FIXTURES
from jira_helpers import CLOUD_URL, DC_URL, FakeJira, cloud_settings, dc_settings
from spec2backlog.config import Settings
from spec2backlog.jira.client import JiraClient
from spec2backlog.jira.plan import build_plan, substitute
from spec2backlog.jira.runner import JiraRunService, RunBusyError
from spec2backlog.schema import Backlog
from spec2backlog.storage.runs import RunStore

SAMPLE = Backlog.model_validate(json.loads((FIXTURES / "sample_backlog.json").read_text()))
N_ISSUES = 3 + 6 + 2
N_LINKS = 5


async def no_sleep(_: float) -> None:
    return None


def service(settings: Settings, tmp_path: Path) -> JiraRunService:
    return JiraRunService(settings, RunStore(tmp_path / "runs.db"), lambda: JiraClient(settings, sleep=no_sleep))


def keys_of(view) -> dict[str, str]:  # type: ignore[no-untyped-def]
    return {i.local_id: i.key for i in view.items if i.key}


# --- Preflight ---------------------------------------------------------------


@respx.mock
async def test_missing_spike_type_fails_before_any_create(tmp_path: Path) -> None:
    fake = FakeJira(respx.mock, CLOUD_URL, issue_types=("Epic", "Story", "Task", "Sub-task"))
    view = await service(cloud_settings(), tmp_path).start(SAMPLE)
    assert view.status == "failed_preflight"
    assert '"Spike"' in (view.error or "") and "Settings → Jira mapping → Spike" in (view.error or "")
    assert fake.create_calls == []


@respx.mock
async def test_unknown_project_fails_preflight(tmp_path: Path) -> None:
    fake = FakeJira(respx.mock, CLOUD_URL, project="OTHER")
    view = await service(cloud_settings(), tmp_path).start(SAMPLE)
    assert view.status == "failed_preflight" and "EXP does not exist" in (view.error or "")
    assert fake.create_calls == []


@respx.mock
async def test_preflight_fix_then_resume(tmp_path: Path) -> None:
    FakeJira(respx.mock, CLOUD_URL, issue_types=("Epic", "Story", "Task", "Sub-task"))
    store = RunStore(tmp_path / "runs.db")
    first = JiraRunService(cloud_settings(), store, lambda: JiraClient(cloud_settings(), sleep=no_sleep))
    run_id = (await first.start(SAMPLE)).id
    fixed = cloud_settings(jira_issue_type_spike="Task")
    view = await JiraRunService(fixed, store, lambda: JiraClient(fixed, sleep=no_sleep)).resume(run_id)
    assert view.status == "completed"


# --- Execution ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("settings_fn", "base", "search"),
    [(cloud_settings, CLOUD_URL, "/rest/api/2/search/jql"), (dc_settings, DC_URL, "/rest/api/2/search")],
)
@respx.mock
async def test_requests_match_substituted_plan(settings_fn, base, search, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    settings = settings_fn()
    fake = FakeJira(respx.mock, base, search_path=search)
    view = await service(settings, tmp_path).start(SAMPLE)

    assert view.status == "completed"
    assert view.counts == {"created": N_ISSUES + N_LINKS}
    keys = keys_of(view)
    plan = build_plan(SAMPLE, settings)
    expected = [(s.path, substitute(s.body, keys, view.label)) for s in plan.steps]
    assert fake.create_calls == expected
    assert all(i.url == f"{base}/browse/{i.key}" for i in view.items if i.key)
    assert all(view.label in fields["labels"] for fields in fake.issues.values())


@respx.mock
async def test_links_blocker_blocks_dependent(tmp_path: Path) -> None:
    fake = FakeJira(respx.mock, CLOUD_URL)
    keys = keys_of(await service(cloud_settings(), tmp_path).start(SAMPLE))
    pairs = {(lk["inwardIssue"]["key"], lk["outwardIssue"]["key"]) for lk in fake.links}
    assert (keys["E1-T1"], keys["E1-T2"]) in pairs  # E1-T2 depends on E1-T1
    assert (keys["E3-T1"], keys["E1-T1"]) in pairs  # cross-epic: E1-T1 depends on E3-T1


@respx.mock
async def test_failure_mid_run_stops_and_reports(tmp_path: Path) -> None:
    fake = FakeJira(respx.mock, CLOUD_URL, fail_on={5: 400})  # 3 epics, 1st ticket ok, 2nd ticket fails
    view = await service(cloud_settings(), tmp_path).start(SAMPLE)
    assert view.status == "partial"
    states = [(i.local_id, i.state) for i in view.items]
    assert states[:5] == [("E1", "created"), ("E2", "created"), ("E3", "created"), ("E1-T1", "created"), ("E1-T2", "failed")]
    assert all(state == "planned" for _, state in states[5:])
    failed = view.items[4]
    assert "summary: Simulated failure" in (failed.error or "") and failed.key is None
    assert view.items[3].url == f"{CLOUD_URL}/browse/{view.items[3].key}"
    assert len(fake.create_calls) == 5


# --- Resume ------------------------------------------------------------------


@respx.mock
async def test_resume_after_failure_creates_no_duplicates(tmp_path: Path) -> None:
    fake = FakeJira(respx.mock, CLOUD_URL, fail_on={5: 400})
    svc = service(cloud_settings(), tmp_path)
    first = await svc.start(SAMPLE)
    view = await svc.resume(first.id)
    assert view.status == "completed"
    assert all(len(keys) == 1 for keys in fake.issues_by_summary().values())
    assert len(fake.issues) == N_ISSUES and len(fake.links) == N_LINKS
    assert keys_of(view)["E1"] == keys_of(first)["E1"]


@pytest.mark.parametrize("lost_at", [5, 11, 13])  # a ticket, a sub-task, a link
@respx.mock
async def test_lost_response_adopted_on_resume(lost_at: int, tmp_path: Path) -> None:
    fake = FakeJira(respx.mock, CLOUD_URL, fail_on={lost_at: "lost"})
    svc = service(cloud_settings(), tmp_path)
    first = await svc.start(SAMPLE)
    assert first.status == "partial"
    assert first.items[lost_at - 1].state == "in_progress"
    assert "Outcome unknown" in (first.items[lost_at - 1].error or "")

    view = await svc.resume(first.id)
    assert view.status == "completed"
    assert len(fake.issues) == N_ISSUES, "no duplicate issue"
    assert len(fake.links) == N_LINKS, "no duplicate link"
    assert all(len(keys) == 1 for keys in fake.issues_by_summary().values())


@respx.mock
async def test_resume_completed_run_is_noop(tmp_path: Path) -> None:
    fake = FakeJira(respx.mock, CLOUD_URL)
    svc = service(cloud_settings(), tmp_path)
    done = await svc.start(SAMPLE)
    calls_before = len(respx.mock.calls)
    again = await svc.resume(done.id)
    assert again.status == "completed" and keys_of(again) == keys_of(done)
    assert len(respx.mock.calls) == calls_before
    assert len(fake.create_calls) == N_ISSUES + N_LINKS


@respx.mock
async def test_concurrent_resume_rejected(tmp_path: Path) -> None:
    FakeJira(respx.mock, CLOUD_URL, fail_on={5: 400})
    svc = service(cloud_settings(), tmp_path)
    run_id = (await svc.start(SAMPLE)).id
    lock = svc._locks[run_id]
    await lock.acquire()
    try:
        with pytest.raises(RunBusyError):
            await svc.resume(run_id)
    finally:
        lock.release()


@respx.mock
async def test_resume_after_restart(tmp_path: Path) -> None:
    fake = FakeJira(respx.mock, CLOUD_URL, fail_on={7: "lost"})
    settings = cloud_settings()
    run_id = (await service(settings, tmp_path).start(SAMPLE)).id
    store = RunStore(tmp_path / "runs.db")
    store.set_status(run_id, "running")  # as if the process died mid-run
    assert store.reset_running() == 1  # startup hook
    view = await JiraRunService(settings, store, lambda: JiraClient(settings, sleep=no_sleep)).resume(run_id)
    assert view.status == "completed" and len(fake.issues) == N_ISSUES


@respx.mock
async def test_skipped_links_reported_not_sent(tmp_path: Path) -> None:
    data = json.loads(SAMPLE.model_dump_json())
    data["epics"][0]["tickets"][0]["depends_on"] = ["E9-T9"]
    fake = FakeJira(respx.mock, CLOUD_URL)
    view = await service(cloud_settings(), tmp_path).start(Backlog.model_validate(data))
    skipped = [i for i in view.items if i.state == "skipped"]
    assert [(i.local_id, i.error) for i in skipped] == [("E1-T1>E9-T9", "no such ticket in the backlog")]
    assert view.status == "completed" and len(fake.links) == N_LINKS - 1

