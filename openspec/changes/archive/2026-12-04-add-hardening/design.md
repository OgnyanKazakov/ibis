# Design

## Context

- **Validation today:** the UI validates the backlog with pure functions in `frontend/src/model/backlog.ts`. Those are the blocking problems, and they mirror the backend schema.
- **Settings:** handled by `versions/` (store, validation, seed) and shown as one tab per document by `SettingsPage`.
- **Logging:** nothing is configured. Two modules have loggers (the seed drift warning and the background-run failure), and nothing sets a level or format.
- **Seed files:** `proposal/templates.py` finds `prompts/` and `rules/` at `Path(__file__).parents[4]`. That only works when running from source, and breaks once the package is installed in an image.
- **Docker:** Docker 27 with Compose v2 runs through Colima on this machine. You approved starting Colima for the image check.

## Goals / Non-Goals

**Goals:**
- The TL sees structural problems in a backlog while editing, and the architect can tune the limits.
- An operator on the target machine can trace any request or run through the logs, without the logs ever holding PRD content or secrets.
- `docker compose up -d` gives the whole app on one port, with data kept in a volume.

**Non-Goals:**
- Server-side warnings for API or CLI users. The warnings are a review aid in the UI, and the CLI output is unchanged.
- Log shipping, metrics, tracing, alerting.
- TLS, authentication, or a reverse proxy configuration.

## Decisions

### D1. Warnings are computed in the browser
`model/warnings.ts` exports `reviewWarnings(backlog, checks) -> Warning[]`, a pure function like `validate()`. `Warning` is `{kind, message, itemIds}`, where `itemIds` drives the jump links.

The TL edits locally, so the warnings follow every keystroke with no request, and the backlog may be half-edited (a backend `Backlog` model would reject it).

*Alternative:* a backend endpoint. Rejected: a debounced request for each edit, plus a lenient model just for warnings, would buy nothing that the UI needs.

### D2. Near-duplicates use bigram similarity on normalized summaries
- **Normalizing:** lowercase, punctuation replaced by spaces, whitespace collapsed.
- **Duplicates:** identical normalized text.
- **Similarity:** the Dice coefficient on character bigrams.

On the sample data, the spec's near-duplicate pair scores 0.93, while unrelated summaries in the sample backlog score at most 0.26, and "Capture a receipt photo" against "Store receipts securely" scores 0.5. So a 0.85 default flags rephrasings, not shared topics. The lower bound of 0.5 keeps an architect from setting a value that would flag nearly everything.

**Comparisons are pairwise** within each group: epics, all tickets, and the sub-tasks of each ticket. A backlog has well under 200 tickets, so O(n²) costs nothing.

**One warning per pair:** a pair matched as a duplicate is not also reported as a near-duplicate.

### D3. Cycles found with a depth-first search in backlog order
- **Graph:** an edge goes from a ticket to each ticket it depends on. Missing targets are left out of the graph and reported separately.
- **Search:** a depth-first search with an explicit stack, in backlog order, which records each back edge's cycle path.
- **Reporting:** each cycle is rotated to start at its earliest ticket in backlog order and de-duplicated by its set of members, so the same loop is reported once, in a stable form, for example "Dependency cycle: E1-T1 → E1-T2 → E2-T1 → E1-T1".
- **Self-dependency:** a ticket that depends on itself is reported as a one-ticket cycle. The plan already skips that link.

### D4. `review_checks` is the fifth Settings document
- **Model:** `versions/review_checks.py` has a `ReviewChecks` model with `extra=forbid`: `max_tickets_per_epic: int` from 1 to 100 (default 12), and `near_duplicate_similarity: float` from 0.5 to 1.0 (default 0.85).
- **Wiring:** `validate_content` and `DOCUMENTS` gain the document, and `seed_config` seeds `ReviewChecks().model_dump()`. On an existing database only this document is created. The store needs nothing new.
- **Settings UI:** a "Review checks" tab with two number inputs.
- **Draft screens:** they load the active review checks once, through `useReviewChecks()`. If that call fails, they fall back to the defaults and say so.

### D5. Logging
`logging_setup.configure(settings)` runs in `create_app`. It is idempotent and replaces only its own handler, so pytest's caplog still works.

- **`text` format:** `2026-12-04T10:00:00Z INFO spec2backlog.jira run.item created rid=… run=… local_id=E1 key=EXP-1`
- **`json` format:** one object per line, with the event's fields merged in. It uses only the standard library: a `logging.Formatter` subclass and `json.dumps`.
- **Request IDs:** a `contextvars.ContextVar` holds the request ID. An HTTP middleware sets it from `X-Request-ID`, after checking it is at most 64 characters of letters, digits, `-` and `_`, or from `uuid4().hex[:12]`. The middleware logs `http.request` with method, path, status and `duration_ms`, and sets the response header.
- **UI file requests** (paths outside `/api`) are logged at DEBUG.
- **Background runs:** the task copies the context when it is created, so its log lines keep the request ID of the request that started them.
- **Events** are logged with `log.info("run.item created", extra={"fields": {...}})`, which the formatters render.
- **What is never logged:** content fields. Events carry only IDs, counts, keys, versions, statuses and durations. A test captures logs across a full flow and searches them for a PRD marker, a token and ticket descriptions.

### D6. Unexpected errors
- **The handler:** an `Exception` handler returns `{"error": "internal_error", "message": "Unexpected server error", "request_id"}` with 500, and logs `log.exception` under the request ID. The handlers that already exist keep their status codes.
- **In the UI:** `describeError` adds "Reference: <id>" to any error body that has a `request_id`.
- **Screen crashes:** an `ErrorBoundary` class component wraps `<main>`. It shows "Something went wrong on this screen", the error message, and a **Reload** button that calls `location.reload()`.
- **Backend unreachable:** the App keeps the health state. A `NetworkError` shows a banner with **Retry**, which re-runs the health check.

### D7. Seed content directory
`Settings.seed_content_dir: Path | None`.
- When it is `None`, the current repo-relative default is used, so running from source is unchanged.
- When it is set, the folder must contain `rules/breakdown.md` and `prompts/`. The error names `SEED_CONTENT_DIR`.
- `seed_config` gets the folder from the settings, and `DEFAULT_CONTENT_ROOT` stays only as the fallback for source checkouts.

### D8. Docker image and Compose
The `Dockerfile` at the repo root has two stages.

**Stage 1, `node:24-slim`:**

```
COPY frontend/package.json frontend/package-lock.json → npm ci
COPY frontend/ → npm run build   (dist)
```

**Stage 2, `python:3.12-slim`:**

```
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY backend/pyproject.toml backend/src → pip install --no-cache-dir .
COPY prompts/ rules/ NOTICE → /app
COPY --from=ui dist → /app/frontend-dist
useradd app; mkdir /data; chown app /data; USER app
ENV FRONTEND_DIST_DIR=/app/frontend-dist SEED_CONTENT_DIR=/app DATABASE_PATH=/data/spec2backlog.db
EXPOSE 8000
HEALTHCHECK CMD python -c "urllib.request.urlopen('http://127.0.0.1:8000/api/health')"
CMD uvicorn spec2backlog.main:create_app --factory --host 0.0.0.0 --port 8000
```

- **`.dockerignore`** excludes `**/.venv`, `**/node_modules`, `**/dist`, `**/.env`, `data/`, `docs/target-env-evidence/`, `openspec/`, `backend/tests/` and `.git`.
- **Image tags:** the base images use major/minor tags, `python:3.12-slim` and `node:24-slim`. Digest pinning is left to the team's registry policy and noted in the README.
- **`docker-compose.yml`:** a single service `spec2backlog`:

  ```
  build: .
  image: spec2backlog:local
  env_file: backend/.env
  ports: ["${S2B_PORT:-8000}:8000"]
  volumes: [s2b-data:/data]
  restart: unless-stopped
  ```

  The `.env` inside the container uses the same keys. `FRONTEND_DIST_DIR`, `SEED_CONTENT_DIR` and `DATABASE_PATH` come from the image, so they must stay empty or unset in `.env`, which the README says.
- **vLLM:** reached at `VLLM_BASE_URL` on the network. Nothing in the image assumes localhost.

### D9. Verification on this machine
After tasks 1–5 pass, start Colima, as you approved:
1. Build the image, then run `docker compose` with `LLM_PROVIDER=fake` from a test env file.
2. Check `/api/health`, `/`, `/settings/rules`, the health status, a draft that survives `down`/`up`, that the process runs as non-root, and that the image holds no `.env` or `node_modules`.
3. Stop the stack.

Colima stays running unless you ask to stop it.

## Risks / Trade-offs

- **[Near-duplicate false positives]** → The threshold is a Settings value, and warnings never block.
- **[Warnings exist only in the UI]** → This matches their purpose. If a later need appears, the TypeScript checks are small enough to port.
- **[A logging bug leaking content]** → Events take explicit field dicts, never model objects, and a full-flow test searches the logs for content.
- **[An image built here differs from one built on the target machine, for example by CPU architecture]** → The Dockerfile has no architecture-specific steps, and the runbook check builds on the target machine.
- **[Unpinned base image digests]** → The README notes it. The tags are stable major/minor lines.
