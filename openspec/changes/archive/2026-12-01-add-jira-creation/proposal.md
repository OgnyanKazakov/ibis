# Proposal

## Why

The proposal pipeline (M2) produces a reviewed backlog, but it still has to be typed into Jira by hand. That manual step is exactly what the tool exists to remove. Milestone 3 (PROJECT_GOAL.md §5.4, §12) adds deterministic, approval-gated creation in Jira Cloud **and** Data Center. It must be safe to retry: a failure halfway through must never leave duplicates, and the run must be resumable.

## What Changes

- **Jira client** for both flavors behind one interface, over REST API v2 (same payloads on Cloud and DC):
  - list projects, read a project's issue types, create an issue, create an issue link, search by label
  - Cloud authenticates with email + API token; DC with a PAT
  - rate limits are honoured
- **Create plan / dry-run:** the exact ordered list of API calls (method, path, body) that creation would make, computed offline. Unresolvable dependencies are listed as skipped links.
- **Create order:** epics, then tickets (parented to their epic), then sub-tasks (parented to their ticket), then "Blocks" links for `depends_on`.
- **Field mapping:**
  - issue type names from `JIRA_ISSUE_TYPE_*`
  - DC Epic Link and Epic Name fields; Cloud `parent`
  - story points only when `JIRA_STORY_POINTS_FIELD` is set
  - labels sanitized
  - descriptions rendered from goal, scope, acceptance criteria, etc.
- **Preflight:** before the first write, check that the project exists and offers every mapped issue type. If not, stop with a clear fix (e.g. "set `JIRA_ISSUE_TYPE_SPIKE=Task`").
- **Runs, stored in SQLite** (new, stdlib `sqlite3`): each create run stores a snapshot of the approved backlog and a local-ID → Jira-key mapping recorded as each issue is created.
- **Run label:** every issue in a run gets one label `s2b-<run id>`. On resume it is used to adopt an issue whose create response was lost, so no duplicates are made.
- **Partial failure and resume:** creation stops at the first failure and reports what was created (with links) and what failed. Resume continues from where the run stopped.
- **API:**
  - `GET /api/jira/projects`
  - `POST /api/jira/plan`
  - `POST /api/jira/runs`
  - `GET /api/jira/runs/{id}`
  - `POST /api/jira/runs/{id}/resume`
- **New settings:**
  - `JIRA_EPIC_NAME_FIELD`: Data Center epics require an "Epic Name" field.
  - `JIRA_LINK_TYPE`: default "Blocks".
  - `DATABASE_PATH`
  - Jira credentials for the selected flavor are checked when Jira is first used, as the backend-service spec already says.

Out of scope: editing existing Jira issues, per-user credentials, the UI (M4), and runs against a real Jira (deferred to the target environment).

## Capabilities

### New Capabilities
- `jira-client`: communication with Jira Cloud and Data Center: authentication, the read and create operations the tool needs, rate limits, and error reporting without secrets.
- `jira-creation`: turning an approved backlog into Jira issues and links: plan and dry-run, mapping, preflight, ordered creation, run records, idempotency, partial failure, resume, and results.

### Modified Capabilities
- `backend-service`: adds `JIRA_EPIC_NAME_FIELD`, `JIRA_LINK_TYPE` and `DATABASE_PATH`, and defines when Jira credentials are validated.

## Impact

- Code: `backend/src/spec2backlog/jira/` (client, flavors, mapping, plan, runner), `storage/` (SQLite run store), `api/jira.py`, settings, `.env.example`, README.
- Dependencies: none new (`httpx`, stdlib `sqlite3`; `respx` for tests).
- Data: a SQLite file at `DATABASE_PATH` (git-ignored).
- External: Jira, only when a run is approved. Tests mock all Jira HTTP traffic.
