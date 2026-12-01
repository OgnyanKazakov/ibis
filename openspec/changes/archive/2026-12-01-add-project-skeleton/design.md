# Design

## Context

The repo is empty apart from `PROJECT_GOAL.md`, `INTERVIEW_DECISIONS.md` and `openspec/`. See proposal.md for scope. Requirements are in `specs/backlog-schema`, `specs/backend-service` and `specs/llm-client`. This milestone fixes the layout and seams that M2–M5 plug into, so the main design question is where the boundaries go, not the details of any one feature.

## Goals / Non-Goals

**Goals:**
- Fix a repo layout and module boundaries that later milestones extend without moving files around.
- One settings object, validated at startup, that already covers all settings the MVP will need, including the unconfirmed environment facts.
- A test harness where an accidental real network call is impossible to miss.

**Non-Goals:**
- No real vLLM calls, prompts content, Jira HTTP, SQLite tables, frontend or Docker in this change.
- No deterministic review warnings (cycles, duplicates, size). Those come in M5 and work on the schema defined here.

## Decisions

### Repo layout
```
backend/
  pyproject.toml
  src/spec2backlog/
    main.py            # FastAPI app factory, /api/health
    config.py          # Settings
    schema/backlog.py  # Epic, Ticket, Subtask, Backlog
    llm/base.py        # LLMClient protocol, StructuredResult / LLMValidationError
    llm/fake.py        # FakeLLMClient
    llm/factory.py     # provider selection from Settings
  tests/
    conftest.py        # network block, settings fixtures
    fixtures/sample_prd.md, sample_backlog.json
prompts/               # README placeholder (epics.md, tickets.md arrive in M2)
rules/                 # README placeholder (editable breakdown rules, M2)
frontend/              # created in M4
.env.example
```
A `src/` layout under `backend/` keeps the backend independent of the future `frontend/` and Docker context. `prompts/` and `rules/` sit at the repo root because they hold the initial, seed versions of content that architects later edit through the Settings UI (versioned in SQLite, M4).

### Settings: `pydantic-settings` (needs approval)
It gives typed env and `.env` loading with environment-over-file precedence, plus one aggregated validation error that matches the fail-fast spec. Secrets are typed as `SecretStr`, so they never render in reprs, errors or health output.
*Alternative:* a ~40-line stdlib `.env` parser feeding a plain Pydantic model. It avoids the dependency but re-implements precedence and quoting. We'll use this if the dependency isn't approved. The spec is the same either way.

Cross-field rules use a model validator: `vllm` provider requires `VLLM_BASE_URL` and `VLLM_MODEL`, and `VLLM_MAX_CONTEXT_TOKENS` must be ≥ 8192. Per-flavor Jira credential checks are **not** made at startup. They run when the Jira layer is first used (M3), so the app runs in fake mode with no Jira config.

### Unconfirmed facts as settings
The issue type names (`JIRA_ISSUE_TYPE_*`), Epic Link and story-points field IDs, and context window are settings with defaults, grouped under `settings.jira.issue_types` and `settings.llm`. The schema keeps its own fixed vocabulary (`Story|Task|Spike|Bug`, sub-task). Translating that vocabulary to Jira names is a pure mapping in M3. This keeps the LLM-facing schema stable across Jira instances.

### Schema: one model for both LLM output and the edited draft
`Backlog`/`Epic`/`Ticket`/`Subtask` are Pydantic v2 models with `extra="forbid"` and a `Field(description=...)` on every field. The descriptions feed the JSON Schema that M2 passes to vLLM and embeds in prompts. `Subtask` has no `subtasks` field, and `extra="forbid"` rejects nesting. Unique `local_id`s are checked by a `Backlog` model validator. Dependency integrity is intentionally *not* validated (spec: warnings later).
Per-pass response models (e.g. "2–8 epics without tickets" for Pass 1) are M2 concerns and will be thin wrappers around these models.
*Alternative considered:* separate LLM and draft models. Rejected for now because it means two sources of truth for the same fields.

### LLM client seam
`LLMClient` is a Protocol with one async method, `complete_structured(messages, schema: type[BaseModel]) -> BaseModel`. It raises `LLMValidationError(raw, errors)` on non-JSON or invalid output. Parsing and validation are shared helper code, so the fake and the future vLLM client behave the same on bad output. `FakeLLMClient(responses: list[str | dict])` pops responses in order, appends to `.calls`, and raises `FakeScriptExhausted` when empty. Retry-once-with-error is orchestration logic for M2, not part of the client.

### Network block in tests
An autouse fixture in `conftest.py` monkeypatches `socket.socket.connect` (and `create_connection`) to raise, allowing only loopback for the FastAPI `TestClient`. This uses only the stdlib, so `pytest-socket` isn't needed. `respx` is added now for the M3 Jira tests.

### Tooling
Install with a plain `pyproject.toml` (hatchling build backend) and `pip install -e ".[dev]"` in a venv. Python 3.12 is pinned via `requires-python`. No linter is added in this change, since adding one needs approval.

## Risks / Trade-offs

- [The single model may not fit vLLM structured outputs (e.g. `maxLength` or unsupported keywords in xgrammar)] → M2 adds a test that the exported schema compiles in vLLM's guided decoding. The models can then be adjusted without changing the spec's field contract.
- [The `pydantic-settings` approval is pending] → The stdlib fallback is designed above, so task 2 can go either way.
- [The settings surface is larger than M1 uses] → Each setting is in `.env.example` with a comment naming the milestone that consumes it.
