# Proposal

## Why

Milestones 1–4 deliver the full flow, but three things are still missing before the team can run it day to day:
- **Review warnings.** The TL gets no help spotting a weak breakdown: an oversized or empty epic, near-duplicate tickets, a dependency on a ticket that no longer exists, or a dependency cycle. PROJECT_GOAL §5.3 asks for exactly these checks.
- **Logs and error states.** When something goes wrong on the target machine, there are no logs to read. An unexpected server error reaches the UI as a bare 500, and a crash while drawing a screen blanks the page.
- **Deployment.** There is no way to deploy other than running `uvicorn` by hand.

This change is milestone 5 (hardening).

## What Changes

- **Review warnings in the UI:** non-blocking checks on the Tickets step and the Dry-run step, each with a way to jump to the item:
  - an epic with more tickets than allowed, or with none
  - duplicate or near-duplicate summaries among epics, among tickets, and among the sub-tasks of one ticket
  - a dependency on a ticket that is not in the backlog
  - a dependency cycle, with the cycle spelled out

  The create confirmation mentions how many warnings are open. Warnings never block creation; the existing blocking field errors stay as they are.
- **A fifth Settings document, "Review checks":** the limits behind the warnings, versioned like the other documents, with a form on its own Settings tab. It holds the maximum tickets per epic (default 12) and how similar two summaries must be to count as near-duplicates (default 0.85). Version 1 is seeded with the defaults.
- **Logging:**
  - `LOG_LEVEL` and `LOG_FORMAT` (`text` or `json`).
  - One line per API request, with method, path, status, duration and a request ID. The request ID is also returned in an `X-Request-ID` header.
  - Event lines for proposals, Jira runs (start, each created key, failure, completion), Settings saves, and draft creation and deletion.
  - Logs never contain secrets, PRD text, prompts, model output or issue descriptions.
- **Error states:**
  - An unexpected server error returns JSON `{"error": "internal_error", "request_id": …}`, and the traceback is logged under that request ID. The UI shows the reference.
  - A crash while drawing a screen shows a recovery message with a reload button instead of a blank page.
  - The header shows a banner when the backend cannot be reached.
- **Deployment:**
  - A multi-stage `Dockerfile` that builds the UI with Node and serves it from the Python backend, in one image and one port, as a non-root user, with a health check.
  - A `docker-compose.yml` with one service, the `.env` file, and a named volume for the SQLite database.
  - vLLM stays external.
  - A new `SEED_CONTENT_DIR` setting tells an installed package where `prompts/` and `rules/` are. Today the code finds them relative to the source tree, which breaks once the package is installed in an image.
- **Docs:** README sections for deployment, logging and review warnings, and a runbook check for deploying on the target machine.

## Capabilities

### New Capabilities
- `review-warnings`: the deterministic, non-blocking checks on a backlog and how the UI presents them.
- `observability`: request and event logging, request IDs, what may never be logged, and how unexpected errors are reported.
- `deployment`: the container image and Compose setup.

### Modified Capabilities
- `config-versions`: a fifth document, `review_checks`, with its content rules and seed.
- `settings-ui`: a Review checks tab.
- `backend-service`: the `LOG_LEVEL`, `LOG_FORMAT` and `SEED_CONTENT_DIR` settings.
- `review-ui`: warnings on the Tickets and Dry-run steps, the warning count in the create confirmation, the crash screen, and the backend-unreachable banner.

## Impact

- **Backend:**
  - `versions/` gains the `ReviewChecks` model, its validation and its seed.
  - new `logging_setup.py` and request middleware in `main.py`
  - event logging in the proposal API, the Jira runner, the Settings API and the draft API
  - a JSON 500 handler
  - the seed content directory becomes a setting
- **Frontend:**
  - new `model/warnings.ts` (pure checks), a `WarningList` component, and warnings on the Tickets and Dry-run steps
  - the Review checks tab
  - an error boundary, the reference shown in error messages, and the backend-unreachable banner
- **New files:** `Dockerfile`, `.dockerignore` and `docker-compose.yml` at the repo root. No new Python or npm packages. The base images are `python:3.12-slim` and `node:24-slim`.
- **Verification:** with your OK, Colima is started on this machine so the image can be built and run with the fake model. The real deployment against vLLM and Jira becomes a runbook check.
- **Out of scope:**
  - authentication and TLS: the tool runs over VPN, and TLS belongs to the reverse proxy
  - log shipping and metrics backends
  - running vLLM in Compose
  - the milestone 6 evaluation
