# Tasks

## 1. Scripted fake model

- [x] 1.1 Add `ScriptedFakeLLM` (epics answers in order, ticket answers per epic ID, validated, exhaustion → `FakeScriptExhausted`), the `LLM_FAKE_SCRIPT` setting (file must exist and be JSON with `epics` and `tickets`), and the factory wiring. Add the setting to `.env.example`. Verify with pytest:
  - ticket answers routed by epic regardless of call order
  - a used-up script giving 502 `model_unavailable` over HTTP
  - a malformed script failing startup naming the setting
  - the `.env.example` completeness test

## 2. Fake Jira server and launcher

- [x] 2.1 Add `backend/tests/e2e/fake_jira_server.py` (the endpoints from design D2 and its control API). Verify with pytest by pointing the app's real `JiraClient` at it, served by uvicorn on a free localhost port: project list, a run that creates 16 items, the n-th write failing, and the label search finding issues
- [x] 2.2 Add `backend/tests/e2e/serve_e2e.py` (temporary folder, the script built from the fixtures, fake Jira and app on localhost, `/_e2e/jira`, env file ignored). Verify by starting it and checking `/api/health`, `/`, `/_e2e/jira`, and a proposal that returns the scripted epics, then stopping it cleanly

## 3. Playwright setup

- [x] 3.1 Add `@playwright/test` 1.65.0, `playwright.config.ts` (Chromium, `workers: 1`, `webServer` building the UI and starting the launcher, traces and screenshots on failure), the npm scripts `e2e` and `e2e:install`, and the git-ignore entries. Make vitest include only `src/**/*.test.*` and `tsconfig` include `e2e`. Verify that `npm run e2e:install` succeeds, that `npm test` collects no e2e specs, that `npm run check` passes, and that `npm audit` is clean

## 4. Specs

- [x] 4.1 Write `e2e/helpers.ts` and `e2e/flow.spec.ts`:
  1. Paste the PRD, propose epics, delete E3, and generate tickets.
  2. Edit a summary and move a ticket, then reload and check the edits are kept.
  3. Dry-run, confirm, and get a partial run from a failed 5th write.
  4. Resume to completed, with the links shown.
  5. Check the fake Jira state: 11 issues, no duplicates, correct parents.

  Verify it passes
- [x] 4.2 Write `e2e/settings.spec.ts`: save rules, then propose and check the Tickets step shows the new rules version; show a diff with the added line marked; restore with the confirmation; save a Jira mapping change and see it in the dry-run's issue types. Verify it passes
- [x] 4.3 Write `e2e/warnings.spec.ts` (a duplicate and a cycle appear and go away, and a review checks limit changes the warnings) and `e2e/errors.spec.ts` (the not-found draft page, and the backend-unreachable banner with Retry via route interception). Verify they pass

## 5. Docs and full run

- [x] 5.1 Document the e2e suite in the README and `docs/SETUP.md`: install the browser once, `npm run e2e`, what it starts, where failure traces go, and offline browser installs. Verify the documented commands as written
- [x] 5.2 Run `npm run e2e` three times in a row (it must pass every time), plus the backend suite, `npm run check`, `npm test`, the build, `npm audit` and `openspec validate add-browser-e2e --strict`. Verify all pass

## Workflow follow-up

- After review, archive with `openspec archive add-browser-e2e`.
