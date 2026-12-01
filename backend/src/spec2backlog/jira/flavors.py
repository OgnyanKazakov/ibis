"""The few things that differ between Jira Cloud and Data Center."""

from __future__ import annotations

import base64
from typing import Any, Protocol

from spec2backlog.config import JiraFlavor, Settings
from spec2backlog.jira.errors import JiraNotConfiguredError


class JiraFlavorStrategy(Protocol):
    name: str
    search_path: str

    def auth_headers(self) -> dict[str, str]: ...
    def epic_fields(self, summary: str) -> dict[str, Any]: ...
    def ticket_parent_fields(self, epic_key: str) -> dict[str, Any]: ...


class CloudFlavor:
    name = "cloud"
    # Cloud replaced /search with /search/jql (enhanced JQL search).
    search_path = "/rest/api/2/search/jql"

    def __init__(self, email: str | None = None, api_token: str | None = None) -> None:
        self._email = email
        self._token = api_token

    def auth_headers(self) -> dict[str, str]:
        raw = f"{self._email}:{self._token}".encode()
        return {"Authorization": "Basic " + base64.b64encode(raw).decode()}

    def epic_fields(self, summary: str) -> dict[str, Any]:
        return {}

    def ticket_parent_fields(self, epic_key: str) -> dict[str, Any]:
        return {"parent": {"key": epic_key}}


class DataCenterFlavor:
    name = "datacenter"
    search_path = "/rest/api/2/search"

    def __init__(
        self, pat: str | None = None, epic_link_field: str | None = None, epic_name_field: str | None = None
    ) -> None:
        self._pat = pat
        self._epic_link_field = epic_link_field
        self._epic_name_field = epic_name_field

    def auth_headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._pat}"}

    def epic_fields(self, summary: str) -> dict[str, Any]:
        return {self._epic_name_field: summary} if self._epic_name_field else {}

    def ticket_parent_fields(self, epic_key: str) -> dict[str, Any]:
        if not self._epic_link_field:
            raise JiraNotConfiguredError(
                ["JIRA_EPIC_LINK_FIELD"], "Data Center attaches tickets to epics via the Epic Link custom field."
            )
        return {self._epic_link_field: epic_key}


def flavor_for(settings: Settings) -> JiraFlavorStrategy:
    """Build the strategy from settings. Credentials may be absent (e.g. offline dry-run)."""
    if settings.jira_flavor is JiraFlavor.CLOUD:
        token = settings.jira_api_token.get_secret_value() if settings.jira_api_token else None
        return CloudFlavor(settings.jira_email, token)
    if settings.jira_flavor is JiraFlavor.DATACENTER:
        pat = settings.jira_pat.get_secret_value() if settings.jira_pat else None
        return DataCenterFlavor(pat, settings.jira_epic_link_field, settings.jira_epic_name_field)
    raise JiraNotConfiguredError(["JIRA_FLAVOR"])
