import base64
import json

import httpx
import pytest
import respx

from jira_helpers import CLOUD_URL, DC_URL, PAT, TOKEN, FakeJira, cloud_settings, dc_settings
from spec2backlog.config import load_settings
from spec2backlog.jira.client import JiraClient
from spec2backlog.jira.errors import JiraNotConfiguredError, JiraRequestError, JiraUnavailableError
from spec2backlog.jira.flavors import CloudFlavor, DataCenterFlavor


async def no_sleep(_: float) -> None:
    return None


# --- Flavors -----------------------------------------------------------------


def test_cloud_basic_auth() -> None:
    header = CloudFlavor("bot@acme.test", "tok").auth_headers()["Authorization"]
    assert header == "Basic " + base64.b64encode(b"bot@acme.test:tok").decode()


def test_dc_bearer_auth() -> None:
    assert DataCenterFlavor("pat-1").auth_headers() == {"Authorization": "Bearer pat-1"}


def test_parent_shapes() -> None:
    assert CloudFlavor().ticket_parent_fields("EXP-1") == {"parent": {"key": "EXP-1"}}
    dc = DataCenterFlavor("p", epic_link_field="customfield_10014", epic_name_field="customfield_10011")
    assert dc.ticket_parent_fields("EXP-1") == {"customfield_10014": "EXP-1"}
    assert dc.epic_fields("Epic A") == {"customfield_10011": "Epic A"}
    assert CloudFlavor().epic_fields("Epic A") == {}


def test_dc_without_epic_link_field() -> None:
    with pytest.raises(JiraNotConfiguredError, match="Settings → Jira mapping → Epic Link field"):
        DataCenterFlavor("p").ticket_parent_fields("EXP-1")


# --- Configuration -----------------------------------------------------------


@respx.mock(assert_all_called=False)
def test_missing_token_fails_before_any_request(respx_mock: respx.MockRouter) -> None:
    settings = load_settings(llm_provider="fake", jira_flavor="cloud", jira_email="bot@acme.test")
    with pytest.raises(JiraNotConfiguredError) as exc:
        JiraClient(settings)
    assert exc.value.missing == ["JIRA_BASE_URL", "JIRA_API_TOKEN"]
    assert respx_mock.calls.call_count == 0


# --- Operations --------------------------------------------------------------


@respx.mock
async def test_cloud_request_auth_and_path() -> None:
    route = respx.get(f"{CLOUD_URL}/rest/api/2/project").respond(json=[{"key": "EXP", "name": "Expenses"}, {"key": "PAY", "name": "Payments"}])
    async with JiraClient(cloud_settings()) as client:
        projects = await client.list_projects()
    assert [(p.key, p.name) for p in projects] == [("EXP", "Expenses"), ("PAY", "Payments")]
    request = route.calls.last.request
    assert request.headers["authorization"].startswith("Basic ")
    assert request.url.path.startswith("/rest/api/2/")


@respx.mock
async def test_dc_request_bearer() -> None:
    route = respx.get(f"{DC_URL}/rest/api/2/project").respond(json=[])
    async with JiraClient(dc_settings()) as client:
        await client.list_projects()
    assert route.calls.last.request.headers["authorization"] == f"Bearer {PAT}"


@respx.mock
async def test_create_issue_returns_key() -> None:
    route = respx.post(f"{CLOUD_URL}/rest/api/2/issue").respond(201, json={"key": "EXP-12"})
    async with JiraClient(cloud_settings()) as client:
        key = await client.create_issue({"fields": {"summary": "x"}})
    assert key == "EXP-12"
    assert json.loads(route.calls.last.request.content) == {"fields": {"summary": "x"}}


@respx.mock
async def test_project_issue_types_and_links() -> None:
    respx.get(f"{CLOUD_URL}/rest/api/2/project/EXP").respond(json={"issueTypes": [{"name": "Epic"}, {"name": "Task"}]})
    respx.get(f"{CLOUD_URL}/rest/api/2/issue/EXP-4").respond(
        json={"fields": {"issuelinks": [{"type": {"name": "Blocks"}, "inwardIssue": {"key": "EXP-3"}}]}}
    )
    async with JiraClient(cloud_settings()) as client:
        assert await client.project_issue_types("EXP") == ["Epic", "Task"]
        links = await client.issue_links("EXP-4")
    assert [(link.type_name, link.other_key) for link in links] == [("Blocks", "EXP-3")]


@respx.mock
async def test_search_by_label_cloud_and_dc() -> None:
    cloud = respx.get(f"{CLOUD_URL}/rest/api/2/search/jql").respond(
        json={"issues": [{"key": "EXP-1", "fields": {"summary": "S"}}]}
    )
    dc = respx.get(f"{DC_URL}/rest/api/2/search").respond(json={"issues": []})
    async with JiraClient(cloud_settings()) as client:
        found = await client.search_by_label("EXP", "s2b-1a2b3c4d")
    async with JiraClient(dc_settings()) as client:
        await client.search_by_label("EXP", "s2b-1a2b3c4d")
    assert [(f.key, f.summary) for f in found] == [("EXP-1", "S")]
    assert cloud.calls.last.request.url.params["jql"] == 'project = "EXP" AND labels = "s2b-1a2b3c4d"'
    assert dc.called


# --- Rate limits & errors ----------------------------------------------------


@respx.mock
async def test_rate_limited_once_then_created() -> None:
    sleeps: list[float] = []

    async def record(seconds: float) -> None:
        sleeps.append(seconds)

    route = respx.post(f"{CLOUD_URL}/rest/api/2/issue").mock(
        side_effect=[httpx.Response(429, headers={"Retry-After": "1"}), httpx.Response(201, json={"key": "EXP-1"})]
    )
    async with JiraClient(cloud_settings(), sleep=record) as client:
        assert await client.create_issue({"fields": {}}) == "EXP-1"
    assert route.call_count == 2 and sleeps == [1.0]


@respx.mock
async def test_retry_after_capped_and_limited() -> None:
    sleeps: list[float] = []

    async def record(seconds: float) -> None:
        sleeps.append(seconds)

    route = respx.post(f"{CLOUD_URL}/rest/api/2/issue").respond(503, headers={"Retry-After": "120"})
    async with JiraClient(cloud_settings(), sleep=record) as client:
        with pytest.raises(JiraRequestError, match="503"):
            await client.create_issue({"fields": {}})
    assert route.call_count == 4 and sleeps == [30.0, 30.0, 30.0]


@respx.mock
async def test_validation_error_not_retried_and_field_surfaced() -> None:
    route = respx.post(f"{DC_URL}/rest/api/2/issue").respond(
        400, json={"errorMessages": [], "errors": {"customfield_10011": "Epic Name is required."}}
    )
    async with JiraClient(dc_settings(), sleep=no_sleep) as client:
        with pytest.raises(JiraRequestError) as exc:
            await client.create_issue({"fields": {}})
    assert route.call_count == 1
    assert "customfield_10011: Epic Name is required." in str(exc.value)
    assert PAT not in str(exc.value)


@respx.mock
async def test_unreachable() -> None:
    respx.get(f"{CLOUD_URL}/rest/api/2/project").mock(side_effect=httpx.ConnectError("refused"))
    async with JiraClient(cloud_settings()) as client:
        with pytest.raises(JiraUnavailableError) as exc:
            await client.list_projects()
    assert CLOUD_URL in str(exc.value) and TOKEN not in str(exc.value)


@respx.mock
async def test_fake_jira_smoke() -> None:
    fake = FakeJira(respx.mock, CLOUD_URL)
    async with JiraClient(cloud_settings()) as client:
        key = await client.create_issue({"fields": {"summary": "S", "labels": ["s2b-x"]}})
        assert [i.key for i in await client.search_by_label("EXP", "s2b-x")] == [key]
    assert fake.issues_by_summary() == {"S": [key]}
