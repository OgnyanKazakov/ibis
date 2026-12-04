# Design

## Context

- **Existing fakes:** `FakeLLMClient` (ordered script) and `tests/fakes.py:RoutingFakeLLM` (per-epic answers) exist, but only inside pytest. A running service with `LLM_PROVIDER=fake` has an empty script.
- **Jira fake:** `tests/jira_helpers.py:FakeJira` is a respx mock, so it only works inside the test process. A browser test needs Jira as a real HTTP endpoint that the backend process calls.
- **Serving:** the backend serves the built UI when `FRONTEND_DIST_DIR` is set. The Jira client builds URLs from `JIRA_BASE_URL`, so pointing it at `http://127.0.0.1:<port>` is enough.
- **Dependencies:** `@playwright/test` is approved, and its Chromium is a one-off download. Python needs nothing new: the fake Jira is a small FastAPI app run by uvicorn, both already dependencies.

## Goals / Non-Goals

**Goals:** the whole app in a real browser and real processes, run deterministically and offline with a single command.

**Non-Goals:**
- Cross-browser runs (Chromium only).
- Visual or screenshot comparison. Screenshots are kept only on failure, for debugging.
- Running in CI. There is no CI yet; the suite is ready for it.
- Load testing.

## Decisions

### D1. `ScriptedFakeLLM` routes by pass and epic
File format (`LLM_FAKE_SCRIPT`):

```json
{
  "epics":   [ <EpicsResponse JSON>, ... ],
  "tickets": { "E1": [ <TicketsResponse JSON>, ... ], "E2": [ ... ] }
}
```

- **Routing:** an `EpicsResponse` request takes the next `epics` answer. A `TicketsResponse` request finds the epic ID in the user message ("for epic E2", the wording the ticket prompt builder already uses and `RoutingFakeLLM` relies on) and takes the next answer for that ID.
- **Validation:** answers go through `parse_structured`, so invalid scripted output behaves like bad model output.
- **When an answer list runs out:** `FakeScriptExhausted`, which already maps to 502 `model_unavailable`.
- **Loading:** the file is read once, at startup. `Settings` validates that the file exists and parses as JSON with the two keys, and the error names `LLM_FAKE_SCRIPT`.

The default e2e script is built from the backend fixtures:
- `epics`: `sample_fake_responses.json` item 0
- `tickets` for E1, E2 and E3: items 1–3, each listed **twice**, because the suite regenerates once

It is written by the launcher at start, so the fixtures stay the single source.

### D2. Fake Jira as a real HTTP server
`backend/tests/e2e/fake_jira_server.py` is a FastAPI app with the same behaviour as `FakeJira`:
- **Read endpoints:**
  - `GET /rest/api/2/project` and `GET /rest/api/2/project/{key}` (issue types)
  - `GET /rest/api/2/search/jql` (Cloud flavor, label search)
  - `GET /rest/api/2/issue/{key}?fields=issuelinks`
- **Write endpoints:** `POST /rest/api/2/issue` (keys `LM-<n>`, starting at 1001) and `POST /rest/api/2/issueLink`.
- **Auth:** it checks for a Basic header and doesn't validate it.
- **Control (test only):**
  - `GET /_control/state`: issues, links and the write log
  - `POST /_control/fail` `{n: status}`: fail the n-th write
  - `POST /_control/reset`

The suite uses the Cloud flavor, which is enough for the UI. Both flavors are already covered by the in-process tests.

### D3. One launcher owns the processes
`python backend/tests/e2e/serve_e2e.py --port 4173`:
1. Makes a temporary folder.
2. Writes the fake script there.
3. Starts the fake Jira with uvicorn on a free port, as a thread in the same process.
4. Starts the app with uvicorn on `--port`, in the same process. The app is configured in the environment:
   - `LLM_PROVIDER=fake`, `LLM_FAKE_SCRIPT=…`
   - `JIRA_FLAVOR=cloud`, `JIRA_BASE_URL=http://127.0.0.1:<jira>`, dummy credentials
   - `FRONTEND_DIST_DIR=frontend/dist`, `DATABASE_PATH=<tmp>/e2e.db`
   - `SEED_CONTENT_DIR=<repo>`
5. Prints `E2E_JIRA_URL=…` and exposes the fake Jira's URL at `GET /_e2e/jira` on the app's port, so specs can reach the control endpoints.

That `/_e2e/jira` route is mounted **only by the launcher**, not by `create_app`.

- **Isolation:** the launcher changes into its temporary folder, where there is no `.env`, and removes every inherited Spec-to-Backlog variable from its environment. A developer's `backend/.env` cannot leak in, and the launcher sets every value it needs explicitly. It stops the fake Jira and deletes the folder on SIGTERM or SIGINT; uvicorn re-raises those signals after a graceful shutdown. Playwright's `webServer.gracefulShutdown` sends SIGTERM.
- **Playwright's `webServer`:** runs `npm run build` and then the launcher, waits for `/api/health`, and stops it afterwards.
- **One server per run:** `workers: 1`. Specs that need a fresh state reset the fake Jira through `/_control/reset` and create their own drafts, so they don't depend on each other's data.

### D4. Specs and helpers
- **Files:** `frontend/e2e/flow.spec.ts`, `settings.spec.ts`, `warnings.spec.ts` and `errors.spec.ts`, plus `helpers.ts` (a fake Jira control client, `newDraftWithPrd(page)`, and `acceptDialogs(page)`, which answers the confirmation dialogs).
- **Selectors:** roles and labels only, the same as the vitest tests, so the e2e suite also guards accessibility names.
- **The backend-unreachable banner:** route interception (`page.route("**/api/health", r => r.abort())`), so the server never has to be stopped.
- **On failure:** traces and screenshots, written to the git-ignored `frontend/test-results/`.

### D5. Keeping vitest and Playwright apart
- `vite.config.ts` test config: `include: ["src/**/*.test.{ts,tsx}"]`.
- Playwright's `testDir` is `e2e`, and its files use `.spec.ts`.
- `tsconfig` includes `e2e`, so `npm run check` type-checks the specs.

## Risks / Trade-offs

- **[Chromium download (~150 MB) needs internet once]** → `npm run e2e:install` is separate and documented. On an offline machine, point `PLAYWRIGHT_BROWSERS_PATH` at a pre-downloaded browser.
- **[Timing flakiness with background runs and autosave]** → Use Playwright's auto-waiting assertions (`toHaveText` and `toBeVisible` with timeouts) instead of sleeps. The app's normal 1 s autosave and polling stay as they are, so the e2e suite tests real timing.
- **[The launcher's same-process uvicorn threads differ from production's single process]** → The app runs exactly as in production (`create_app`). Only the fake Jira shares the process.
