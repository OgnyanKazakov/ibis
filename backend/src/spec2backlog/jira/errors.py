"""Jira errors. None of them carry request headers, so credentials can't leak."""

from __future__ import annotations

from typing import Any

import httpx


class JiraError(Exception):
    """Base class for Jira problems."""


class JiraNotConfiguredError(JiraError):
    def __init__(self, missing: list[str], detail: str | None = None) -> None:
        self.missing = missing
        message = f"Jira is not configured: set {', '.join(missing)}"
        super().__init__(f"{message}. {detail}" if detail else message)


class JiraUnavailableError(JiraError):
    def __init__(self, base_url: str, reason: str = "cannot be reached") -> None:
        self.base_url = base_url
        super().__init__(f"Jira at {base_url} {reason}")


class JiraRequestError(JiraError):
    def __init__(self, status: int, operation: str, messages: list[str]) -> None:
        self.status = status
        self.operation = operation
        self.messages = messages
        detail = "; ".join(messages) if messages else "no details"
        super().__init__(f"Jira {operation} failed with HTTP {status}: {detail}")

    @classmethod
    def from_response(cls, response: httpx.Response, operation: str) -> JiraRequestError:
        messages: list[str] = []
        try:
            body: Any = response.json()
        except ValueError:
            body = None
        if isinstance(body, dict):
            messages.extend(str(m) for m in body.get("errorMessages") or [])
            errors = body.get("errors") or {}
            if isinstance(errors, dict):
                messages.extend(f"{field}: {msg}" for field, msg in errors.items())
        return cls(response.status_code, operation, messages)
