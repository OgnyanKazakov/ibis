# Design

## Context

The baseline specs give us a validated `Backlog` (Epic → Ticket → Sub-task with unique local IDs) and settings that already include the Jira flavor, credentials, issue type names, and the story-points and Epic Link fields. Nothing talks to Jira yet, and nothing is persisted. Real Jira is not reachable from the dev machine, so every behaviour here must be provable against mocked HTTP. See proposal.md for scope.

## Goals / Non-Goals

**Goals:**
- One code path for Cloud and Data Center, with flavor differences isolated in a small strategy object.
- A plan that is the literal script the runner executes, so the dry-run can never drift from reality.
- Crash-safe idempotency: any interruption, including a lost HTTP response, is resumable without duplicates.

**Non-Goals:**
- No parallel creation. Sequential creation is what makes "at most one item in doubt" true, and backlogs are tens of issues, not thousands.
- No updates or deletes in Jira, and no rollback of a partial run. The TL resumes or cleans up manually.
- No Atlassian Rovo MCP integration (an optional later item in PROJECT_GOAL §3).

## Decisions

### REST API v2 on both flavors
Cloud's v3 API needs descriptions in Atlassian Document Format (JSON trees), while DC only has v2, which takes wiki-markup strings. Cloud still serves v2, so we use `/rest/api/2/...` everywhere. Payloads are then identical apart from parent linkage and auth.
*Alternative:* v3 with ADF on Cloud. Rejected because it means two description renderers and roughly twice the test matrix for no user-visible gain.

### Flavor strategy
`JiraFlavorStrategy` has two implementations, `CloudFlavor` and `DataCenterFlavor`. Each provides:
- `auth_headers()`: Basic `email:token` or Bearer PAT
- `epic_fields(epic)`: DC adds `{epic_name_field: summary}`
- `ticket_parent_fields(epic_key)`: Cloud returns `{"parent": {"key": k}}`, DC returns `{epic_link_field: k}`

Sub-tasks use `parent` on both. Everything else is shared.

### Plan = script
`build_plan(backlog, settings) -> Plan`. `Plan.steps` is an ordered list of `Step(local_id, kind: epic|ticket|subtask|link, method, path, body)`. In the body, unknown keys appear as `"{E1}"` placeholders and the run label as `"{RUN_LABEL}"`.
- **Dry-run** returns the plan with the placeholders.
- **The runner** walks the same steps, substituting from the key map.

A test asserts that the requests the runner sends equal the substituted plan.

### Link direction
For `A depends_on B`, the plan creates `POST /rest/api/2/issueLink` with `{"type": {"name": JIRA_LINK_TYPE}, "inwardIssue": {"key": B}, "outwardIssue": {"key": A}}`. Jira's create-link endpoint treats `inwardIssue` as the link's *source*, so with the standard "Blocks" type this reads "B blocks A" and "A is blocked by B".
The naming is counter-intuitive, so it lives in one function (`dependency_link_body`) with a named test. It is listed as a target-environment check. When checking for an existing link during resume, either direction counts.

### Descriptions
These are rendered as Jira wiki markup by a pure function:
- `h3.` section headings
- `*` bullets for scope and acceptance criteria
- the original text otherwise

A footer line `_Created by Spec-to-Backlog (run s2b-xxxx)_` helps people trace a batch.

### Storage: stdlib sqlite3
`RunStore` uses a small schema with WAL mode and one connection per operation (FastAPI handlers run in a threadpool, and runs are low-volume):
- `runs(id TEXT PK, label, project_key, flavor, backlog_json, status, created_at, updated_at)`
- `run_items(run_id, ordinal, local_id, kind, state, jira_key, error, PRIMARY KEY(run_id, ordinal))`

`state` is one of `planned | in_progress | created | failed | skipped`. Run `status` is one of `pending | running | completed | partial | failed_preflight`.
Writes happen **before** each create (`in_progress`) and **immediately after** (`created` with key). That ordering is what makes "at most one item in doubt" true.
*Alternative:* SQLAlchemy. Rejected because it's a new dependency for two tables.

### Idempotency and resume
- **Run label:** `s2b-` plus 8 hex characters from `uuid4`, added to every issue in the run.
- **Resume:** items already `created` are skipped. For the single `in_progress` item:
  - **issue:** JQL `project = KEY AND labels = "s2b-…"` returns the run's issues. An issue whose key isn't recorded is that item's (sanity check: its summary matches the item's). It is adopted, otherwise the item is created anew.
  - **link:** fetch the dependent issue's `issuelinks`. If a link of the type to the blocker exists, mark it created.
- **`failed` items** are retried on resume. A 400 field error stays failed until config is fixed. A transport error usually succeeds the second time.
- **Concurrency:** a process-wide `asyncio.Lock` per run ID plus the `running` status. At startup, any `running` runs are reset to `partial`, because their process is gone and resume will reconcile the `in_progress` item.

### Preflight
`GET /rest/api/2/project/{key}` returns `issueTypes` on both flavors. We compare it with the set of mapped type names actually used by the backlog. Missing ones produce one message, e.g. `Project EXP has no issue type "Spike" (set JIRA_ISSUE_TYPE_SPIKE, e.g. to "Task")`. On DC we also require `JIRA_EPIC_LINK_FIELD`.

### Rate limiting
The client wraps each request: on 429, or 503 with `Retry-After`, it sleeps for `min(Retry-After, 30)` seconds, up to 3 times. The sleep function is injectable so tests don't wait. Retrying a 429 is safe because Jira didn't process the request.

### Errors
- `JiraNotConfiguredError(missing: list[str])`: HTTP 503.
- `JiraRequestError(status, operation, messages)`: built from `errorMessages` and `errors`.
- `JiraUnavailableError(base_url)`.

None of them read headers back, so credentials can't leak.

## Risks / Trade-offs

- [Atlassian may eventually retire Cloud REST v2] → The client paths are centralised. A v3 + ADF variant can be added inside `CloudFlavor` and the description renderer.
- [Link inward/outward direction behaves differently than documented] → It's isolated in one function and flagged as a target-environment check. The fix is a one-line swap.
- [A DC project requires other mandatory custom fields] → Jira's 400 field error is shown verbatim with the field ID, the run stops, and resume continues after the config is fixed. Configurable extra fields can come with the M4 Jira mapping settings.
- [Adopting an issue by label when the TL created issues with the same label by hand] → Very unlikely given random labels. The summary sanity check guards against it, and a mismatch is reported rather than adopted.
- [SQLite file lost (container rebuild)] → Runs are history plus resume state only, and Jira itself remains the source of truth. M5 Docker Compose mounts a volume for `DATABASE_PATH`.
