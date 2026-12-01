# Proposal

## Why

Spec-to-Backlog has no code yet. Milestone 1 (PROJECT_GOAL.md §12) gives every later milestone a base to build on: a runnable backend, configuration from the environment, the backlog data model the LLM must fill, and a fake LLM client so the whole pipeline can be tested deterministically without the vLLM box or Jira. We have no sample PRDs and no sandbox Jira yet (INTERVIEW_DECISIONS.md), so a test-first base with no network access is the only way to make progress now.

## What Changes

- New Python 3.12 backend project (FastAPI) with a defined repo layout, a health endpoint, and a pytest suite that runs offline.
- Environment-driven configuration covering the LLM (vLLM URL, key, model, concurrency, provider selection) and Jira (flavor `cloud` | `datacenter`, base URL, credentials per flavor, optional story-points and Epic Link field IDs), with a committed `.env.example`.
- Pydantic backlog schema **Epic → Ticket → Sub-task**, extending PROJECT_GOAL.md §6 with `subtasks` per the interview decisions, plus structural validation and JSON Schema export for later use as vLLM `response_format`.
- An LLM client interface and a deterministic fake implementation that returns scripted, schema-validated responses and records the requests it receives.
- A synthetic sample PRD and a matching sample backlog as test fixtures.
- Placeholder directories for `prompts/` and the editable breakdown rules, so later milestones have a fixed home for them. Their content comes in milestone 2.

Out of scope for this change: the real vLLM client and the two-pass propose flow (M2), Jira clients (M3), SQLite persistence (introduced with drafts), the frontend (M4), and Docker Compose and deterministic warnings (M5).

## Capabilities

### New Capabilities
- `backlog-schema`: the structure and validation rules of a proposed or edited backlog (epics, tickets, sub-tasks, open questions) and its machine-readable JSON Schema.
- `backend-service`: how the backend starts, loads and validates its configuration, protects secrets, and reports health.
- `llm-client`: the contract for obtaining a schema-validated structured response from a language model, and the selectable fake provider used for offline, deterministic operation.

### Modified Capabilities
<!-- None: no existing specs. -->

## Impact

- New code: `backend/` (app package, tests, `pyproject.toml`), `prompts/` and `rules/` placeholders, `.env.example`, a short README section on running the backend and tests.
- Dependencies: FastAPI, Uvicorn, Pydantic v2, `openai` (installed but unused until M2), `httpx`, and for dev pytest and `respx`. **Needs approval** (beyond the suggested stack): `pydantic-settings` for env and `.env` loading. See design.md.
- No external systems are touched. Tests run with outbound network blocked.
