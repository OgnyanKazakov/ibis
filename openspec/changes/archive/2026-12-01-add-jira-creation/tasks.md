# Tasks

## 1. Settings

- [x] 1.1 Add `JIRA_EPIC_NAME_FIELD`, `JIRA_LINK_TYPE` (default `Blocks`) and `DATABASE_PATH` (default `data/spec2backlog.db`), plus a `jira_missing_settings()` helper for per-flavor credential checks. Update `.env.example` and the README, and git-ignore `data/`. Verify with tests for the defaults, the Cloud and DC missing-credential lists, and the `.env.example` completeness test

## 2. Jira client

- [x] 2.1 Implement `CloudFlavor` and `DataCenterFlavor` (auth headers, epic fields, ticket parent fields), and verify with tests for the Basic and Bearer headers and both parent shapes
- [x] 2.2 Implement `JiraClient` (list projects, project issue types, create issue, create link, search by label, read issue links) on REST v2 over httpx. Verify with respx tests for each operation, including the JQL sent for the label search
- [x] 2.3 Add error mapping (field errors, unavailable, not-configured check before any request) and the 429/503 `Retry-After` handling with an injectable sleep. Verify with respx tests for retry-then-success, 400 not retried, field error text, and no secrets in errors

## 3. Mapping and plan

- [x] 3.1 Implement the wiki-markup description renderer and the label sanitizer, and verify with tests for the epic and ticket sections, acceptance-criteria bullets, the footer, and "mobile app" → "mobile-app"
- [x] 3.2 Implement `build_plan` (ordered steps, placeholders, issue type mapping, per-flavor parent fields, story points only when configured, Blocks link direction, skipped links, DC Epic Link requirement). Verify with tests for creation order, Spike→Task, Cloud parent, DC epic link and epic name, story-points presence and absence, link direction, the missing dependency, and that no HTTP request is made

## 4. Run store

- [x] 4.1 Implement `RunStore` on sqlite3 (create run with snapshot and planned items, item state transitions, read run, list `in_progress`, reset `running` → `partial` on startup, create the parent directory). Verify with tests on a temp DB, including reopening the file to simulate a restart

## 5. Runner

- [x] 5.1 Implement preflight (project exists, mapped issue types available, DC Epic Link field), and verify with respx tests that missing Spike and missing DC field fail with zero create calls
- [x] 5.2 Implement sequential execution with key substitution, in-progress and created writes around each step, stop on first failure, and a result with browse URLs. Verify with respx tests that requests match the substituted plan, a mid-run failure produces the created/failed/not-attempted result, and keys are recorded
- [x] 5.3 Implement resume (skip created items, retry failed ones, adopt in-progress issues via the label search with a summary check, check existing links for in-progress links, a completed run is a no-op) and the per-run lock. Verify with respx tests for resume after failure, lost-response adoption with no duplicate create, completed-run no-op, a concurrent resume rejected, and resume after a simulated restart

## 6. API

- [x] 6.1 Add the `/api/jira` router (projects, plan, runs, get run, resume) with 503/404/409 mapping, wire `RunStore` and the client into `create_app`, and run the startup reset. Verify with TestClient + respx tests for the start-run happy path, Jira not configured, unknown run, and a partial run returning 200
- [x] 6.2 Update the README: the Jira endpoints, dry-run, run label and resume behaviour, required token scopes and permissions (Cloud API token for the service account with Browse/Create Issues/Link Issues; DC PAT), and the to-confirm items (Epic Name field, link direction). Verify the documented examples match the implemented request shapes

## 7. Integration check

- [x] 7.1 Run an end-to-end test: take the CLI-produced sample backlog, plan it, run it against a respx-mocked Jira (Cloud and DC variants) that fails once mid-run with a lost response, resume, and check that every item has exactly one issue, links are correct, and the plan equals the requests sent. Then run the full suite and `openspec validate add-jira-creation --strict`, and verify all pass

## Workflow follow-up

- Deferred to the target environment: run against a real test Jira project (Cloud and/or DC) and confirm link direction, the Epic Name / Epic Link field IDs and the issue type names (acceptance criterion 4).
- After review, archive the change with `openspec archive add-jira-creation`.
