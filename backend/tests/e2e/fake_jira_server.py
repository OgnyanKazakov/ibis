"""A fake Jira (REST v2, Cloud flavor) as a real HTTP server, for browser e2e tests.

Same behaviour as tests/jira_helpers.py:FakeJira, but reachable from another
process: projects and issue types, issue and link creation, label search, and
issue links. Issues are numbered LM-1001, LM-1002, ...

Control endpoints (tests only):
  GET  /_control/state   issues, links and every write attempt
  POST /_control/fail    {"5": 400} -> the 5th write from now answers 400, once
  POST /_control/reset   forget everything
"""

from __future__ import annotations

import itertools
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

DEFAULT_TYPES = ("Epic", "Story", "Task", "Spike", "Bug", "Sub-task")


class FakeJiraState:
    def __init__(self, project: str, project_name: str, issue_types: tuple[str, ...]) -> None:
        self.project = project
        self.project_name = project_name
        self.issue_types = issue_types
        self.reset()

    def reset(self) -> None:
        self.issues: dict[str, dict[str, Any]] = {}
        self.links: list[dict[str, Any]] = []
        self.writes: list[dict[str, Any]] = []
        self.fail_on: dict[int, int] = {}
        self._counter = itertools.count(1001)

    def next_write_outcome(self) -> int | None:
        n = len(self.writes)  # writes already recorded, this one included
        return self.fail_on.pop(n, None)


def create_fake_jira(
    project: str = "LM", project_name: str = "Lemon (e2e)", issue_types: tuple[str, ...] = DEFAULT_TYPES
) -> FastAPI:
    state = FakeJiraState(project, project_name, issue_types)
    app = FastAPI(title="Fake Jira (e2e)")
    app.state.jira = state

    @app.get("/rest/api/2/project")
    def projects() -> list[dict[str, str]]:
        return [{"key": state.project, "name": state.project_name}]

    @app.get("/rest/api/2/project/{key}")
    def project(key: str) -> JSONResponse:
        if key != state.project:
            return JSONResponse(status_code=404, content={"errorMessages": [f"No project could be found with key '{key}'."]})
        return JSONResponse(content={"key": key, "issueTypes": [{"name": n} for n in state.issue_types]})

    @app.post("/rest/api/2/issue")
    async def create_issue(request: Request) -> JSONResponse:
        body = await request.json()
        state.writes.append({"path": "/rest/api/2/issue", "body": body})
        failure = state.next_write_outcome()
        if failure:
            return JSONResponse(status_code=failure, content={"errors": {"summary": "Simulated failure (e2e)"}})
        key = f"{state.project}-{next(state._counter)}"
        state.issues[key] = body["fields"]
        return JSONResponse(status_code=201, content={"id": key.split("-")[1], "key": key, "self": f"/rest/api/2/issue/{key}"})

    @app.post("/rest/api/2/issueLink")
    async def create_link(request: Request) -> JSONResponse:
        body = await request.json()
        state.writes.append({"path": "/rest/api/2/issueLink", "body": body})
        failure = state.next_write_outcome()
        if failure:
            return JSONResponse(status_code=failure, content={"errorMessages": ["Simulated link failure (e2e)"]})
        state.links.append(body)
        return JSONResponse(status_code=201, content=None)

    def search(jql: str) -> dict[str, Any]:
        label = jql.split('labels = "', 1)[1].rstrip('"') if 'labels = "' in jql else None
        found = [
            {"key": k, "fields": {"summary": f["summary"]}}
            for k, f in state.issues.items()
            if label is None or label in f.get("labels", [])
        ]
        return {"issues": found}

    @app.get("/rest/api/2/search/jql")
    def search_cloud(jql: str) -> dict[str, Any]:
        return search(jql)

    @app.get("/rest/api/2/search")
    def search_dc(jql: str) -> dict[str, Any]:
        return search(jql)

    @app.get("/rest/api/2/issue/{key}")
    def issue(key: str) -> JSONResponse:
        if key not in state.issues:
            return JSONResponse(status_code=404, content={"errorMessages": ["Issue does not exist"]})
        links = []
        for link in state.links:
            if link["outwardIssue"]["key"] == key:
                links.append({"type": link["type"], "inwardIssue": link["inwardIssue"]})
            elif link["inwardIssue"]["key"] == key:
                links.append({"type": link["type"], "outwardIssue": link["outwardIssue"]})
        return JSONResponse(content={"key": key, "fields": {"issuelinks": links, **state.issues[key]}})

    # --- Control ------------------------------------------------------------------------

    @app.get("/_control/state")
    def control_state() -> dict[str, Any]:
        return {"issues": state.issues, "links": state.links, "writes": state.writes}

    @app.post("/_control/fail")
    async def control_fail(request: Request) -> dict[str, Any]:
        """{"5": 400}: the 5th write after this call fails once with that status."""
        body = await request.json()
        base = len(state.writes)
        state.fail_on = {base + int(n): int(status) for n, status in body.items()}
        return {"fail_on": state.fail_on}

    @app.post("/_control/reset")
    def control_reset() -> dict[str, bool]:
        state.reset()
        return {"reset": True}

    return app
