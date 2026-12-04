# Proposal

## Why

Every layer is tested on its own:
- the backend in-process (pytest, `TestClient`, respx)
- the UI against an in-memory fake backend (vitest)

Nothing yet tests the **real running app**: the built UI, served by the real backend process over real HTTP, clicked through in a real browser. That is where integration bugs hide. The Compose path-override bug found while writing `docs/SETUP.md` is one example: each part passed its own tests. You asked for browser end-to-end tests with Playwright.

## What Changes

- **A scripted fake model for a running service:** with `LLM_PROVIDER=fake`, a new `LLM_FAKE_SCRIPT` setting names a JSON file of scripted answers.
  - Pass-1 answers are given in order.
  - Pass-2 answers are given per epic ID, so the answers don't depend on the order of parallel calls.
  - Without the setting, behaviour is unchanged: no answers, so proposals fail with "model unavailable".
- **A fake Jira HTTP server for tests** (`backend/tests/e2e/fake_jira_server.py`): it serves the Jira REST v2 calls the app uses, keeps issues and links in memory, and can be told to fail the n-th write. A control endpoint lets tests read its state and set failures.
- **An e2e launcher** (`backend/tests/e2e/serve_e2e.py`) that starts the fake Jira and the real app (built UI, scripted model, a temporary database) on free localhost ports, for Playwright to drive.
- **A Playwright suite** in `frontend/e2e/`, run headless in Chromium with `npm run e2e`:
  - **The full flow:** paste a PRD, propose epics, delete one, generate tickets, edit and move a ticket, reload to check persistence, dry-run, create, a run that stops part-way, resume, and Jira links shown. The fake Jira is then checked for no duplicates and correct parenting.
  - **Settings:** edit and save the rules, see the next proposal's provenance, view a diff, restore.
  - **Review warnings:** create a duplicate and a cycle and see them, then change the review checks limit.
  - **Error states:** a 404 draft page, and the backend-down banner when the API is unreachable.
- **Dependencies (approved):** `@playwright/test` 1.65.0 as a dev dependency, plus a one-off Chromium download (`npx playwright install chromium`). `npm test` (vitest) does not change and does not run the e2e suite.

## Capabilities

### New Capabilities
- `browser-e2e`: the browser end-to-end suite: what it covers, that it runs fully offline against fakes, and how it is run.

### Modified Capabilities
- `llm-client`: the fake provider can be scripted from a file in a running service.
- `backend-service`: the `LLM_FAKE_SCRIPT` setting.

## Impact

- **Backend:**
  - `llm/fake.py` gains `ScriptedFakeLLM`, and `llm/factory.py` loads it when `LLM_FAKE_SCRIPT` is set
  - the new setting is validated (the file exists and is valid JSON)
- **Tests:**
  - `backend/tests/e2e/`: the fake Jira server, the launcher and the script fixture, plus pytest tests for the fake Jira and the scripted model
  - `frontend/e2e/*.spec.ts` and `frontend/playwright.config.ts`
- **Frontend tooling:** the `@playwright/test` dev dependency, the npm scripts `e2e` and `e2e:install`, git-ignored `test-results/` and `playwright-report/`, and vitest excluding `e2e/`.
- **Docs:** README and `docs/SETUP.md` sections on running the e2e suite.
- **Unchanged:** app behaviour with the real model and Jira. `LLM_FAKE_SCRIPT` only applies when `LLM_PROVIDER=fake`.
