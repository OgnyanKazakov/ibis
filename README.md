# Spec-to-Backlog

An internal tool where a tech lead or architect pastes a PRD, reviews an LLM-proposed breakdown into Jira **Epics → Tickets → Sub-tasks**, edits it, and creates the approved backlog in Jira. The LLM runs on our own vLLM server. The model only proposes; deterministic code creates the issues.

- Goal and scope: [`PROJECT_GOAL.md`](PROJECT_GOAL.md), refined by [`INTERVIEW_DECISIONS.md`](INTERVIEW_DECISIONS.md)
- Plans and specs: [`openspec/`](openspec/)

> Status: milestone 3 (Jira). The backend turns a PRD into a draft backlog through the vLLM server, and creates an approved backlog in Jira Cloud or Data Center with dry-run and safe resume. The UI and Docker come in later milestones.

## Backend: run and test

Requires Python 3.12. The commands below use [uv](https://docs.astral.sh/uv/), which also downloads 3.12 if it's missing. Plain `python3.12 -m venv .venv && .venv/bin/pip install -e ".[dev]"` works too.

```bash
cd backend
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -e ".[dev]"

# configuration: settings are read from the environment and from ./.env
cp ../.env.example .env        # then edit; LLM_PROVIDER=fake needs no vLLM box

# run (validates config at startup; a bad setting stops it with a clear message)
LLM_PROVIDER=fake .venv/bin/uvicorn spec2backlog.main:create_app --factory --port 8000
curl http://localhost:8000/api/health

# tests (outbound network is blocked during tests)
.venv/bin/pytest
```

## Frontend: the review UI

React + Vite + TypeScript in [`frontend/`](frontend/). Requires Node 20+ and npm.

The flow: **Spec** (paste the PRD, choose the Jira project) → **Epics** (edit, add, delete, reorder) → **Tickets** (edit epics, tickets and sub-tasks, move tickets between epics, set dependencies, regenerate or retry an epic) → **Dry-run** (the exact Jira requests) → **Results** (progress, links, Resume). Every edit autosaves to the draft, so a reload or a closed tab loses nothing. Once a run starts, the draft is locked; use **Copy into a new draft** to keep working.

**Development** (two terminals; Vite forwards `/api` to the backend):

```bash
# terminal 1
cd backend && LLM_PROVIDER=fake .venv/bin/uvicorn spec2backlog.main:create_app --factory --port 8000
# terminal 2
cd frontend && npm ci && npm run dev        # open http://localhost:5173
```

With `LLM_PROVIDER=fake` there is no model: proposing answers `502` and the UI says "The model server is unavailable" with the reason. The draft list, the Spec step and saving work; real proposals need the vLLM box.

**Build and serve from the backend** (one process, one port):

```bash
cd frontend && npm ci && npm run build      # writes frontend/dist
cd ../backend && FRONTEND_DIST_DIR=../frontend/dist .venv/bin/uvicorn spec2backlog.main:create_app --factory --port 8000
# open http://localhost:8000
```

**Checks and tests** (the tests run against an in-memory fake backend; real `fetch` is blocked):

```bash
cd frontend
npm run check     # TypeScript, strict
npm test          # vitest + Testing Library
```

## Proposing a backlog

The model works in two passes, and the TL can edit between them:

1. **Epics:** `POST /api/propose/epics` with `{"spec_text", "project_key", "extra_instructions"?}` returns 2–8 epics plus `open_questions`.
2. **Tickets:** `POST /api/propose/tickets` with `{"spec_text", "backlog", "extra_instructions"?, "epic_ids"?}`. `backlog` is the (edited) draft. Each selected epic gets one model call (parallel up to `LLM_MAX_CONCURRENCY`), which returns tickets with sub-tasks.

The endpoints are stateless. An invalid model answer is retried once with the errors appended. IDs are renumbered by code (`E1-T2-S1`). Status codes:
- `422`: bad input.
- `413`: the prompt would not fit `VLLM_MAX_CONTEXT_TOKENS`.
- `502`: the model failed in pass 1.
- `200` with `failures`: some epics in pass 2 failed. Retry them with `epic_ids`.

**CLI**, to try a PRD before the UI exists:

```bash
cd backend
# offline, with scripted model responses
.venv/bin/python -m spec2backlog.cli propose tests/fixtures/sample_prd.md --project EXP \
  --fake-responses tests/fixtures/sample_fake_responses.json

# against the real vLLM box (uses VLLM_* from .env)
.venv/bin/python -m spec2backlog.cli propose path/to/prd.md --project PAY --instructions "mobile only" > backlog.json
```

The backlog JSON goes to stdout and progress/failures to stderr. Exit codes: `0` success, `1` failed, `3` some epics failed.

Prompts live in [`prompts/`](prompts/) and team rules in [`rules/breakdown.md`](rules/breakdown.md). Both are re-read on every run.

## Drafts

A draft keeps the TL's work between requests and page reloads: the pasted PRD, the project key, extra instructions, the step reached (`spec`, `epics`, `tickets`, `plan`, `results`) and the backlog being edited. Drafts live in the same SQLite file as Jira runs (`DATABASE_PATH`).

| Endpoint | Purpose |
|---|---|
| `POST /api/drafts` `{"spec_text", "project_key", "extra_instructions"?, "title"?, "step"?, "backlog"?}` | Create a draft (201). The title defaults to the spec's first heading or first line, cut to 80 characters. |
| `GET /api/drafts` | List drafts, most recently updated first (`id`, `title`, `project_key`, `step`, `revision`, `updated_at`) |
| `GET /api/drafts/{id}` | Read a draft, including `runs` (the Jira runs started from it, newest first) |
| `PUT /api/drafts/{id}` `{"base_revision", "title", "spec_text", "project_key", "extra_instructions", "step", "backlog"}` | Save the whole draft. Returns it with `revision` increased by one. |
| `DELETE /api/drafts/{id}` | Delete a draft (204). Its Jira run records are kept. |

- **Incomplete backlogs are fine.** `backlog` is stored as-is (any JSON object, or `null`), so an empty summary still autosaves. It is validated when it is used: proposing tickets, the dry-run and creating.
- **Stale saves are refused.** `base_revision` must be the draft's current revision. Otherwise the response is `409` with `{"error": "draft_conflict", "current": <the newer draft>}`, so a second browser tab cannot silently overwrite the first.
- Status codes: `404` unknown draft, `409` stale save, `413` request over 2 MB, `422` malformed body (for example a `backlog` that is not an object).

## Creating the backlog in Jira

Creation is deterministic code that runs only when the TL starts it. The model is never involved. All calls use Jira REST API v2 on both Cloud and Data Center.

| Endpoint | Purpose |
|---|---|
| `GET /api/jira/projects` | Projects the service account can see |
| `POST /api/jira/plan` `{"backlog"}` | **Dry-run**: the exact ordered calls (method, path, body), computed offline. `${E1}` stands for keys not created yet, and `${RUN_LABEL}` for the run label. Unresolvable dependencies are listed under `skipped_links`. |
| `POST /api/jira/runs` `{"backlog", "draft_id"?, "background"?}` | Start a run. By default it blocks and returns the result. `draft_id` records the draft it came from; an unknown draft is `404` before anything is sent to Jira. |
| `GET /api/jira/runs/{id}` | Read a run |
| `POST /api/jira/runs/{id}/resume` `{"background"?}` (body optional) | Continue a stopped run |

**What a run does:**
1. **Preflight**, before any write: the project must exist and have every issue type the backlog uses. On Data Center, `JIRA_EPIC_LINK_FIELD` must also be set. A failure creates nothing and names the setting to fix (status `failed_preflight`).
2. Create epics, then tickets (Cloud: `parent` = epic; DC: Epic Link field = epic, and epics also get `JIRA_EPIC_NAME_FIELD`), then sub-tasks (`parent` = ticket), then one `JIRA_LINK_TYPE` link per dependency ("dependency blocks dependent"). Issues are created one at a time.
3. Every issue gets the run label `s2b-xxxxxxxx`, so the batch is easy to find in Jira. Each local ID → Jira key is saved to SQLite (`DATABASE_PATH`) as soon as it's created.
4. On the first failure the run **stops** with status `partial`. The result lists created items (with browse URLs), the failed item with Jira's error, and items not attempted (`planned`).

**Resume** never creates duplicates:
- Created items are skipped, and items Jira rejected are retried.
- If a response was lost (the request went out but no answer came back), the item stays `in_progress`. Resume then searches the project for the run label and adopts the issue instead of creating it again. For links, it checks the issue's existing links.
- Runs interrupted by a restart are resumable.
- A second concurrent resume is rejected with `409`.

**Background runs** (what the UI uses): with `"background": true`, start and resume answer `202` at once with the run as it stands (`pending`, or the previous status on resume) and execute after responding. Poll `GET /api/jira/runs/{id}` (the UI does so every second) until the status is no longer `pending` or `running`. Item states and `counts` show the progress. A second start or resume of the same run while it executes is `409`. Without the flag, runs block exactly as before, which is what the CLI and scripts use.

```bash
curl -s -X POST localhost:8000/api/jira/runs -H 'Content-Type: application/json' \
  -d '{"backlog": <backlog>, "draft_id": "<draft id>", "background": true}'      # 202 {"id": ..., "status": "pending", ...}
curl -s localhost:8000/api/jira/runs/<id>                                         # poll: running -> completed/partial
curl -s -X POST localhost:8000/api/jira/runs/<id>/resume -H 'Content-Type: application/json' -d '{"background": true}'
```

If the service stops during a background run, the run is marked resumable at the next start, like any interrupted run.

Status codes:
- `202`: a background start or resume was accepted.
- `503`: Jira not configured (the missing settings are listed).
- `502`: Jira error on a direct read.
- `404`: unknown run, or unknown `draft_id`.
- `409`: the run is busy.
- `200`: a partial or failed-preflight run.

### Jira account and permissions

Use a **service account**. Its credentials stay in the backend's `.env` only.
- **Cloud:** `JIRA_EMAIL` + `JIRA_API_TOKEN` (an API token of that account). With a scoped token, grant `read:jira-work` and `write:jira-work`.
- **Data Center:** `JIRA_PAT`, a personal access token of the service account.
- **Project permissions** for the account: *Browse Projects*, *Create Issues*, *Link Issues* (and *Edit Issues* if your scheme requires it to set the parent).
- Every field we set must be on the project's **create screen** for that issue type, or Jira rejects it: labels, the story points field if configured, and on DC Epic Link / Epic Name.

## Configuration

Every setting is listed with comments in [`.env.example`](.env.example). Environment variables override `.env`, and empty values count as unset.

| Group | Settings |
|---|---|
| LLM | `LLM_PROVIDER` (`vllm`/`fake`), `VLLM_BASE_URL`, `VLLM_API_KEY`, `VLLM_MODEL`, `VLLM_MAX_CONTEXT_TOKENS`, `LLM_MAX_CONCURRENCY` |
| Generation | `LLM_TEMPERATURE` (0.2), `LLM_MAX_OUTPUT_TOKENS` (8192, below the context window), `LLM_TIMEOUT_SECONDS` (180), `VLLM_ENABLE_THINKING` (false) |
| Jira | `JIRA_FLAVOR` (`cloud`/`datacenter`), `JIRA_BASE_URL`, `JIRA_DEFAULT_PROJECT`, `JIRA_EMAIL` + `JIRA_API_TOKEN` (Cloud), `JIRA_PAT` (Data Center) |
| Jira mapping | `JIRA_STORY_POINTS_FIELD`, `JIRA_EPIC_LINK_FIELD`, `JIRA_EPIC_NAME_FIELD` (DC), `JIRA_LINK_TYPE` (`Blocks`), `JIRA_ISSUE_TYPE_{EPIC,STORY,TASK,SPIKE,BUG,SUBTASK}` |
| Storage | `DATABASE_PATH` (`data/spec2backlog.db`, git-ignored): drafts and Jira runs |
| UI | `FRONTEND_DIST_DIR`: folder of the built UI (must contain `index.html`); when set, the backend serves the UI. Leave empty in development. |

### Still to confirm

These values depend on our environment and are not yet confirmed. Each one is a setting with a default, so confirming it never needs a code change:

- `VLLM_MODEL`: the exact served model name (Qwen 3.8 27B).
- `VLLM_MAX_CONTEXT_TOKENS`: must match vLLM's `--max-model-len` (default 32768, minimum 8192).
- `JIRA_ISSUE_TYPE_*`: issue type names in the target projects. If there's no Spike type, set `JIRA_ISSUE_TYPE_SPIKE=Task`.
- `JIRA_EPIC_LINK_FIELD` and `JIRA_EPIC_NAME_FIELD` (Data Center), `JIRA_STORY_POINTS_FIELD`: custom field IDs.
- `JIRA_LINK_TYPE` and link direction: we create "dependency blocks dependent". Verify it once against a real project.

From milestone 4, the Jira mapping values and the files in `prompts/` and `rules/` only provide the **first version**. Architects then edit them in the Settings UI, where they are versioned.

### Checks on the real environment

This development machine cannot reach the vLLM server or Jira, so the tests use fakes and mocked HTTP. Everything that needs the real systems (model name and structured output, Jira field IDs and link direction, a real create and resume, and the browser checks with screenshots) is written up step by step in [`docs/TARGET_ENVIRONMENT_CHECKS.md`](docs/TARGET_ENVIRONMENT_CHECKS.md), with a results table to fill in.

### vLLM server requirements (not built by this project)

- `--max-model-len` ≥ 32k (match `VLLM_MAX_CONTEXT_TOKENS`), and `--api-key` set.
- Structured outputs are on by default. Requests use `response_format: json_schema` with `strict: true`.
- If the default guided-decoding backend rejects a schema keyword (e.g. `maxLength`, `minItems`), choose another backend with `--guided-decoding-backend` (or `--structured-outputs-config` on newer vLLM). Pydantic validation plus one retry still enforce every limit.
- Qwen thinking mode is disabled per request (`chat_template_kwargs.enable_thinking=false`, see `VLLM_ENABLE_THINKING`).
