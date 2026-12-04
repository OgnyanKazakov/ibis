# Tasks

## 1. Settings: review checks and seed folder

- [x] 1.1 Add the `ReviewChecks` model (ranges, defaults) as the fifth document `review_checks`, with validation, seeding with the defaults, and the history and diff support it gets for free. Verify with tests: the defaults, out-of-range values refused with 422 naming the field, a fresh database seeding five documents, and an existing four-document database gaining only `review_checks`
- [x] 1.2 Add the `SEED_CONTENT_DIR`, `LOG_LEVEL` and `LOG_FORMAT` settings with validation, make seeding use `SEED_CONTENT_DIR` (with the source-checkout fallback), and update `.env.example`. Verify with tests: seeding from a custom folder, a folder without `rules/breakdown.md` failing startup naming the setting, `LOG_FORMAT=xml` failing naming it, and the `.env.example` completeness test

## 2. Logging and error reporting

- [x] 2.1 Add `logging_setup` (text and json formatters, the request-ID context variable, idempotent configuration) and the request middleware (`X-Request-ID` checked or generated, one line per API request, UI files at DEBUG). Verify with tests: the ID echoed and logged, an invalid incoming ID replaced, JSON lines that parse with the expected keys, and UI file requests not logged at INFO
- [x] 2.2 Add the event lines (proposals, run start, each item created, failure and end including background runs with their request ID, Settings save and restore, draft create and delete), plus the JSON 500 handler with the logged traceback. Verify with tests: run events for a 16-item run, a background run's lines carrying the starting request ID, a crashing route returning 500 JSON with a request ID and no exception text, and a full flow whose logs contain no PRD marker, token or ticket description

## 3. Review warnings in the UI

- [x] 3.1 Implement `model/warnings.ts` (epic size, empty epics, duplicates and near-duplicates with bigram similarity, missing dependencies, cycles in a stable form) with vitest unit tests for every spec scenario, including the cycle text, no warning for different summaries, one warning per pair, and the sample backlog having no warnings
- [x] 3.2 Add `useReviewChecks` (active review checks, defaults on failure) and a `WarningList` with jump links. Show warnings on the Tickets and Dry-run steps, apart from blocking problems, and add the count to the create confirmation. Verify with component tests: a duplicate appearing and disappearing while editing, the oversized-epic warning following a lowered limit, Create enabled with warnings, and the confirmation naming the warning count
- [x] 3.3 Add the Review checks tab (two number inputs with explanations) to Settings, with fake API support. Verify with component tests: lowering the limit saves a new version, and an out-of-range value shows the named problem

## 4. Error states in the UI

- [x] 4.1 Add the error boundary around the screens, "Reference: <id>" in error messages, and the backend-unreachable banner with Retry. Verify with tests: a component that throws shows the recovery message and Reload, a 500 with a `request_id` shows the reference, and the banner appears when health fails and goes away after a successful Retry

## 5. Container image and Compose

- [x] 5.1 Add the `Dockerfile` (two stages, non-root, health check, `/data`, the seed folder), `.dockerignore` and `docker-compose.yml`. Verify that `docker compose config` succeeds
- [x] 5.2 Start Colima, build the image, and run the stack with `LLM_PROVIDER=fake` from a test env file. Verify:
  - `/api/health`, `/` and `/settings/rules` answer
  - the container turns healthy
  - the process runs as a non-root user
  - the image holds no `.env`, `node_modules` or tests
  - a draft and a Settings version survive `docker compose down` / `up -d`

  Stop the stack afterwards.

## 6. Docs and integration check

- [x] 6.1 Update the README: deployment with Compose (the `.env` keys that must stay unset, the volume, the port, the base image note), logging (levels, format, request IDs, what is never logged) and review warnings. Add a deployment check (build and run with Compose, a real `.env`, health, logs, restart persistence) and a warnings check (a near-duplicate and a cycle on the Tickets step) to `docs/TARGET_ENVIRONMENT_CHECKS.md` and its results table. Verify the documented commands match what was run in 5.2
- [x] 6.2 Run the full backend suite, `npm run check`, `npm test`, the frontend build, `npm audit` and `openspec validate add-hardening --strict`, and verify all pass

## Workflow follow-up

- Deferred to the target environment: the deployment and warnings checks in `docs/TARGET_ENVIRONMENT_CHECKS.md`.
- After review, archive with `openspec archive add-hardening`.
