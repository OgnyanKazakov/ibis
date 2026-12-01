"""Jira REST v2 client for Cloud and Data Center (create-only, plus the reads we need)."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

import httpx

from spec2backlog.config import Settings
from spec2backlog.jira.errors import JiraNotConfiguredError, JiraRequestError, JiraUnavailableError
from spec2backlog.jira.flavors import JiraFlavorStrategy, flavor_for

MAX_RETRIES = 3
MAX_RETRY_AFTER = 30.0
API = "/rest/api/2"

Sleep = Callable[[float], Awaitable[None]]


@dataclass(frozen=True)
class Project:
    key: str
    name: str


@dataclass(frozen=True)
class FoundIssue:
    key: str
    summary: str


@dataclass(frozen=True)
class IssueLink:
    type_name: str
    other_key: str  # the issue on the other end of the link


class JiraClient:
    def __init__(
        self,
        settings: Settings,
        http: httpx.AsyncClient | None = None,
        sleep: Sleep = asyncio.sleep,
        timeout: float = 30.0,
    ) -> None:
        missing = settings.jira_missing_settings()
        if missing:
            raise JiraNotConfiguredError(missing)
        assert settings.jira_base_url is not None
        self.base_url = settings.jira_base_url.rstrip("/")
        self.flavor: JiraFlavorStrategy = flavor_for(settings)
        self._http = http or httpx.AsyncClient(timeout=timeout)
        self._owns_http = http is None
        self._sleep = sleep

    async def __aenter__(self) -> JiraClient:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        if self._owns_http:
            await self._http.aclose()

    def browse_url(self, key: str) -> str:
        return f"{self.base_url}/browse/{key}"

    async def _request(
        self, method: str, path: str, operation: str, *, json: Any = None, params: dict[str, Any] | None = None
    ) -> httpx.Response:
        headers = {"Accept": "application/json", **self.flavor.auth_headers()}
        for attempt in range(MAX_RETRIES + 1):
            try:
                response = await self._http.request(
                    method, f"{self.base_url}{path}", json=json, params=params, headers=headers
                )
            except httpx.TimeoutException:
                raise JiraUnavailableError(self.base_url, "did not answer in time") from None
            except httpx.TransportError:
                raise JiraUnavailableError(self.base_url) from None
            retry_after = response.headers.get("Retry-After")
            throttled = response.status_code == 429 or (response.status_code == 503 and retry_after is not None)
            if throttled and attempt < MAX_RETRIES:
                await self._sleep(_retry_delay(retry_after))
                continue
            if response.status_code >= 400:
                raise JiraRequestError.from_response(response, operation)
            return response
        raise AssertionError("unreachable")  # pragma: no cover

    # --- Reads -------------------------------------------------------------

    async def list_projects(self) -> list[Project]:
        response = await self._request("GET", f"{API}/project", "list projects")
        return [Project(key=p["key"], name=p.get("name", p["key"])) for p in response.json()]

    async def project_issue_types(self, project_key: str) -> list[str]:
        response = await self._request("GET", f"{API}/project/{project_key}", f"read project {project_key}")
        return [t["name"] for t in response.json().get("issueTypes", [])]

    async def search_by_label(self, project_key: str, label: str) -> list[FoundIssue]:
        jql = f'project = "{project_key}" AND labels = "{label}"'
        response = await self._request(
            "GET",
            self.flavor.search_path,
            "search issues",
            params={"jql": jql, "fields": "summary", "maxResults": 1000},
        )
        return [FoundIssue(key=i["key"], summary=i["fields"]["summary"]) for i in response.json().get("issues", [])]

    async def issue_links(self, key: str) -> list[IssueLink]:
        response = await self._request("GET", f"{API}/issue/{key}", f"read issue {key}", params={"fields": "issuelinks"})
        links = []
        for link in response.json().get("fields", {}).get("issuelinks", []):
            other = link.get("inwardIssue") or link.get("outwardIssue") or {}
            if "key" in other:
                links.append(IssueLink(type_name=link["type"]["name"], other_key=other["key"]))
        return links

    # --- Writes ------------------------------------------------------------

    async def create_issue(self, body: dict[str, Any]) -> str:
        response = await self._request("POST", f"{API}/issue", "create issue", json=body)
        return str(response.json()["key"])

    async def create_link(self, body: dict[str, Any]) -> None:
        await self._request("POST", f"{API}/issueLink", "create issue link", json=body)


def _retry_delay(header: str | None) -> float:
    try:
        return min(max(float(header), 0.0), MAX_RETRY_AFTER) if header else 1.0
    except ValueError:
        return 1.0
