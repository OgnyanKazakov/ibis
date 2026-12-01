"""End to end: PRD -> (fake model) backlog via the CLI -> dry-run plan -> Jira run with a
lost response mid-way -> resume. Run against both Cloud and Data Center fakes."""

import json
from pathlib import Path

import pytest
import respx
from fastapi.testclient import TestClient

from conftest import FIXTURES
from jira_helpers import CLOUD_URL, DC_URL, FakeJira, cloud_settings, dc_settings
from spec2backlog.cli import main as cli
from spec2backlog.jira.client import JiraClient
from spec2backlog.jira.plan import substitute
from spec2backlog.jira.runner import JiraRunService
from spec2backlog.llm import FakeLLMClient
from spec2backlog.main import create_app
from spec2backlog.schema import Backlog
from spec2backlog.storage.runs import RunStore


async def no_sleep(_: float) -> None:
    return None


def cli_backlog(capsys: pytest.CaptureFixture[str]) -> dict:  # type: ignore[type-arg]
    code = cli(
        [
            "propose", str(FIXTURES / "sample_prd.md"), "--project", "EXP",
            "--fake-responses", str(FIXTURES / "sample_fake_responses.json"),
        ]
    )
    out, _ = capsys.readouterr()
    assert code == 0
    return json.loads(out)  # type: ignore[no-any-return]


@pytest.mark.parametrize(
    ("settings_fn", "base", "search"),
    [(cloud_settings, CLOUD_URL, "/rest/api/2/search/jql"), (dc_settings, DC_URL, "/rest/api/2/search")],
    ids=["cloud", "datacenter"],
)
@respx.mock
def test_prd_to_jira_with_lost_response_and_resume(settings_fn, base, search, tmp_path: Path, capsys) -> None:  # type: ignore[no-untyped-def]
    backlog_json = cli_backlog(capsys)
    backlog = Backlog.model_validate(backlog_json)
    settings = settings_fn()
    runs = JiraRunService(settings, RunStore(tmp_path / "runs.db"), lambda: JiraClient(settings, sleep=no_sleep))
    api = TestClient(create_app(settings, FakeLLMClient(), jira_runs=runs))

    plan = api.post("/api/jira/plan", json={"backlog": backlog_json}).json()
    n_steps = len(plan["steps"])
    lost_at = n_steps - 3  # somewhere among the later issue/link steps
    fake = FakeJira(respx.mock, base, search_path=search, fail_on={lost_at: "lost"})

    first = api.post("/api/jira/runs", json={"backlog": backlog_json}).json()
    assert first["status"] == "partial"
    final = api.post(f"/api/jira/runs/{first['id']}/resume").json()
    assert final["status"] == "completed"

    # Exactly one Jira issue per backlog item, and exactly the planned writes (none repeated).
    keys = {i["local_id"]: i["key"] for i in final["items"] if i["key"]}
    assert len(fake.issues) == len(list(backlog.iter_local_ids())) == len(keys)
    expected = [(s["path"], substitute(s["body"], keys, final["label"])) for s in plan["steps"]]
    assert fake.create_calls == expected

    # Parenting per flavor, and every dependency as "blocker blocks dependent".
    for epic in backlog.epics:
        for ticket in epic.tickets:
            fields = fake.issues[keys[ticket.local_id]]
            parent = fields["parent"]["key"] if base == CLOUD_URL else fields["customfield_10014"]
            assert parent == keys[epic.local_id]
            for sub in ticket.subtasks:
                assert fake.issues[keys[sub.local_id]]["parent"] == {"key": keys[ticket.local_id]}
    links = {(lk["inwardIssue"]["key"], lk["outwardIssue"]["key"]) for lk in fake.links}
    expected_links = {(keys[d], keys[t.local_id]) for e in backlog.epics for t in e.tickets for d in t.depends_on}
    assert links == expected_links and len(fake.links) == len(expected_links)
