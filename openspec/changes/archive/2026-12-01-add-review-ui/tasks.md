# Tasks

## 1. Drafts backend

- [x] 1.1 Implement `DraftStore` on the shared SQLite file: create with the title taken from the spec, get, list (newest first, without content), save with `base_revision` (409 with the current draft when stale), delete, and list the draft's runs. Verify with tests on a temp DB: title extraction, revision increments, the stale save, an incomplete backlog round-tripped unchanged, and the draft read back after reopening the file
- [x] 1.2 Add the `/api/drafts` router (POST, GET list, GET, PUT, DELETE) with 404 and 409 handling, the 422 non-object check and the 2 MB limit (413), and wire it into `create_app`. Verify with TestClient tests for the create/list/read flow, the two-tabs conflict, the oversized body, and a deleted draft returning 404
- [x] 1.3 Document the draft endpoints in the README and verify the documented request shapes match the tests

## 2. Background runs and the draft link

- [x] 2.1 Add the `draft_id` column to `runs`, added at startup when missing, switch `create_run` to a named-column `INSERT`, and expose `draft_id` on `RunView`. Verify with a test that opens a milestone 3-shaped database, adds the column, and still reads the old run
- [x] 2.2 Implement background `start`/`resume` in `JiraRunService` (busy check, lock acquired in the request and released by the task, task references kept) and the `background` and `draft_id` request fields in `/api/jira` (202, unknown draft → 404 before any Jira call). Verify with TestClient + respx tests: background start polled to `completed`, progress visible mid-run with a gated fake Jira, a background resume of a busy run → 409, an unknown draft → 404 with zero Jira requests, the draft listing its run, and the existing blocking tests unchanged
- [x] 2.3 Update the README Jira section with `background`, polling and `draft_id`, and verify the examples match the tests

## 3. Serving the UI

- [x] 3.1 Add the `FRONTEND_DIST_DIR` setting (validated to contain `index.html`) and the catch-all route in `create_app` (files inside the folder only, `index.html` fallback, `api/` paths keep 404 JSON). Add it to `.env.example`. Verify with tests for a client route returning `index.html`, an asset served, `/api/nope` → 404 JSON, a `..` path that does not escape the folder, a missing build failing startup with the setting named, and the `.env.example` completeness test

## 4. Frontend scaffold

- [x] 4.1 Create `frontend/` with Vite + React + TypeScript (strict), the dev forward of `/api` to `localhost:8000`, the approved dev dependencies, and the scripts `dev`, `build`, `check` (`tsc --noEmit`) and `test` (`vitest run`). Commit `package-lock.json`. Verify that `npm ci`, `npm run check`, `npm run build` and `npm test` all succeed
- [x] 4.2 Add `test/setup.ts`, which blocks `fetch`, and `test/fakeApi.ts`, an in-memory backend for drafts, propose, plan and runs built from the backend fixtures. Add `api/types.ts` and `api/client.ts` (`ApiError`). Verify with a test that an unfaked `fetch` throws, and a type-check test that imports `backend/tests/fixtures/sample_backlog.json` as `Backlog`

## 5. Backlog model

- [x] 5.1 Implement the pure operations in `model/backlog.ts`:
  - add, update, delete and reorder at all three levels
  - move a ticket to another epic
  - `nextId`, which scans the whole backlog
  - delete with dependency cleanup, returning the removed count
  - `validate()`, mirroring the schema

  Verify with vitest unit tests: a moved ticket keeps its ID, a new ticket after a move gets a fresh ID, deleting E1-T1 reports 2 removed dependencies, and the validation cases for empty and overlong summaries, missing acceptance criteria and an empty project key
- [x] 5.2 Implement `model/errors.ts`, which maps 413/422/502 (invalid output or unavailable)/503/409 and Jira errors to plain-language messages with details. Verify with unit tests for each status, including the 413 estimate and limit

## 6. Screens

- [x] 6.1 Add the App shell, the path router (`/`, `/drafts/:id`), `DraftList` (open, new, delete with confirm), `StepNav` and `ErrorNotice`. Verify with component tests for listing, opening a draft at its saved step, and deleting a draft after confirming
- [x] 6.2 Implement `useDraft`: load, 1 s debounced autosave, immediate save on step change, one save at a time, the saved indicator, the conflict state with the load-newer and overwrite choices, and the `beforeunload` guard. Verify with fake-timer tests: a single PUT after rapid edits, "Saved" shown, a 409 stopping further saves, and both conflict choices
- [x] 6.3 Implement `SpecStep` (Jira project picker or a text field when Jira is not configured, disabled until filled) and `EpicsStep` (edit all epic fields, add, delete and reorder, generate tickets, open questions). Verify with component tests: the no-Jira notice, a deleted epic left out of the ticket request, and the 413 message showing both numbers
- [x] 6.4 Implement `TicketsStep`:
  - the tree with field editing at all levels
  - add, delete and reorder at each level, and moving a ticket between epics
  - `DependsOnPicker`
  - the per-epic failure with retry, and regenerate after confirming
  - `ProblemList`, which blocks Dry-run and jumps to the field

  Verify with component tests: the move, delete with the dependency notice, retrying only the failed epic, an empty summary blocking Dry-run, and open questions visible
- [x] 6.5 Implement `PlanStep` (counts, issue types, skipped links, expandable request bodies, server 422 problems, a confirmation naming the project and issue count) and `ResultsStep` (background start with `draft_id`, polling every 1 s, item states and links, Resume, read-only backlog, copy to a new draft). Verify with component tests: no run before confirming, progress then `completed`, a `partial` run resumed, and a reload during a run continuing to poll the same run

## 7. Docs and integration check

- [x] 7.1 Update the README with frontend development (`npm ci`, `npm run dev` beside `uvicorn`), building and serving through `FRONTEND_DIST_DIR`, and running the frontend tests. Verify by following the steps on this machine with `LLM_PROVIDER=fake`, and check with `curl` that the backend serves the built `index.html` at `/` and at `/drafts/x`. Browser checks with screenshots are not done here: they are checks U1–U4 in `docs/TARGET_ENVIRONMENT_CHECKS.md`. Check that section U matches the implemented UI: step names, buttons and messages
- [x] 7.2 Run a frontend flow test against the fake API:
  1. Paste a spec, propose epics, delete one, and generate tickets.
  2. Edit and move a ticket, then reload and check the edits are kept.
  3. Open the dry-run, confirm, and get a `partial` run.
  4. Resume it to `completed`, with links shown.

  Then run the full backend suite, `npm run check`, `npm test`, and `openspec validate add-review-ui --strict`, and verify they all pass

## Workflow follow-up

- Deferred to the target environment: browser checks with screenshots and the full flow against the real vLLM and a test Jira. These are checks U1–U4 in `docs/TARGET_ENVIRONMENT_CHECKS.md`, run with sections P, V and J.
- After review, archive with `openspec archive add-review-ui`, then propose milestone 4b (Settings: versioned rules, prompts and Jira mapping, with run version recording).
