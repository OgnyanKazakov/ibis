"""Shared Jira test settings and a stateful respx-backed fake Jira."""

from __future__ import annotations

import asyncio
import itertools
import json
from typing import Any

import httpx
import respx

from spec2backlog.config import Settings, load_settings

CLOUD_URL = "https://acme.atlassian.net"
DC_URL = "https://jira.acme.internal"
TOKEN = "cloud-SECRET-token"
PAT = "dc-SECRET-pat"


def cloud_settings(**overrides: Any) -> Settings:
    base = dict(
        llm_provider="fake",
        jira_flavor="cloud",
        jira_base_url=CLOUD_URL,
        jira_email="bot@acme.test",
        jira_api_token=TOKEN,
    )
    return load_settings(**{**base, **overrides})


def dc_settings(**overrides: Any) -> Settings:
    base = dict(
        llm_provider="fake",
        jira_flavor="datacenter",
        jira_base_url=DC_URL,
        jira_pat=PAT,
        jira_epic_link_field="customfield_10014",
        jira_epic_name_field="customfield_10011",
    )
    return load_settings(**{**base, **overrides})


class FakeJira:
    """A tiny in-memory Jira behind respx: projects, issue create, links, label search.

    ``fail_on`` maps the n-th create call (1-based, issues and links counted
    together) to a behaviour: an int status code, or "lost" (Jira creates the
    issue but the client sees a connection error).

    ``reject_fields`` rejects (400) any issue that sets one of those fields.
    ``pause_before`` holds the n-th write until ``release`` is set, after
    setting ``paused``, so a test can look at a run while it is executing.
    """

    def __init__(
        self,
        mock: respx.MockRouter,
        base_url: str,
        *,
        project: str = "EXP",
        issue_types: tuple[str, ...] = ("Epic", "Story", "Task", "Spike", "Bug", "Sub-task"),
        search_path: str = "/rest/api/2/search/jql",
        fail_on: dict[int, Any] | None = None,
        pause_before: int | None = None,
        reject_fields: set[str] | None = None,
    ) -> None:
        self.base = base_url
        self.project = project
        self.issue_types = issue_types
        self.fail_on = dict(fail_on or {})
        self.issues: dict[str, dict[str, Any]] = {}
        self.links: list[dict[str, Any]] = []
        self.create_calls: list[tuple[str, dict[str, Any]]] = []  # (path, body) of every write attempt
        self._counter = itertools.count(1)
        self._writes = 0
        self.pause_before = pause_before
        self.reject_fields = set(reject_fields or ())  # like a field missing from the create screen
        self.paused = asyncio.Event()
        self.release = asyncio.Event()
        mock.get(f"{base_url}/rest/api/2/project").mock(side_effect=self._projects)
        mock.get(url__regex=rf"{base_url}/rest/api/2/project/[^/]+$").mock(side_effect=self._project)
        mock.post(f"{base_url}/rest/api/2/issue").mock(side_effect=self._create_issue)
        mock.post(f"{base_url}/rest/api/2/issueLink").mock(side_effect=self._create_link)
        mock.get(f"{base_url}{search_path}").mock(side_effect=self._search)
        mock.get(url__regex=rf"{base_url}/rest/api/2/issue/[^/]+$").mock(side_effect=self._issue)

    # --- handlers ---------------------------------------------------------

    def _projects(self, request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=[{"key": self.project, "name": "Expenses"}])

    def _project(self, request: httpx.Request) -> httpx.Response:
        key = request.url.path.rsplit("/", 1)[-1]
        if key != self.project:
            return httpx.Response(404, json={"errorMessages": [f"No project could be found with key '{key}'."]})
        return httpx.Response(200, json={"key": key, "issueTypes": [{"name": n} for n in self.issue_types]})

    async def _maybe_pause(self) -> None:
        if self.pause_before is not None and self._writes + 1 == self.pause_before:
            self.paused.set()
            await self.release.wait()

    def _write_outcome(self) -> Any:
        self._writes += 1
        return self.fail_on.pop(self._writes, None)

    async def _create_issue(self, request: httpx.Request) -> httpx.Response:
        await self._maybe_pause()
        body = json.loads(request.content)
        self.create_calls.append(("/rest/api/2/issue", body))
        rejected = sorted(self.reject_fields & set(body["fields"]))
        if rejected:
            self._writes += 1
            return httpx.Response(
                400, json={"errors": {f: f"Field '{f}' cannot be set. It is not on the appropriate screen" for f in rejected}}
            )
        outcome = self._write_outcome()
        if isinstance(outcome, int):
            return httpx.Response(outcome, json={"errors": {"summary": "Simulated failure"}})
        key = f"{self.project}-{next(self._counter)}"
        self.issues[key] = body["fields"]
        if outcome == "lost":
            raise httpx.ReadError("connection dropped after Jira created the issue")
        return httpx.Response(201, json={"id": "1", "key": key, "self": f"{self.base}/rest/api/2/issue/{key}"})

    async def _create_link(self, request: httpx.Request) -> httpx.Response:
        await self._maybe_pause()
        body = json.loads(request.content)
        self.create_calls.append(("/rest/api/2/issueLink", body))
        outcome = self._write_outcome()
        if isinstance(outcome, int):
            return httpx.Response(outcome, json={"errorMessages": ["Simulated link failure"]})
        self.links.append(body)
        if outcome == "lost":
            raise httpx.ReadError("connection dropped after Jira created the link")
        return httpx.Response(201)

    def _search(self, request: httpx.Request) -> httpx.Response:
        jql = request.url.params["jql"]
        label = jql.split('labels = "', 1)[1].rstrip('"')
        found = [
            {"key": k, "fields": {"summary": f["summary"]}} for k, f in self.issues.items() if label in f.get("labels", [])
        ]
        return httpx.Response(200, json={"issues": found})

    def _issue(self, request: httpx.Request) -> httpx.Response:
        key = request.url.path.rsplit("/", 1)[-1]
        links = []
        for link in self.links:
            if link["outwardIssue"]["key"] == key:
                links.append({"type": link["type"], "inwardIssue": link["inwardIssue"]})
            elif link["inwardIssue"]["key"] == key:
                links.append({"type": link["type"], "outwardIssue": link["outwardIssue"]})
        return httpx.Response(200, json={"key": key, "fields": {"issuelinks": links}})

    # --- helpers ----------------------------------------------------------

    def issues_by_summary(self) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        for key, fields in self.issues.items():
            out.setdefault(fields["summary"], []).append(key)
        return out
