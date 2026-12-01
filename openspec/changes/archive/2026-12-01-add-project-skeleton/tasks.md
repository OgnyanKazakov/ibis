# Tasks

## 1. Project scaffold

- [x] 1.1 Create the `backend/` src layout, `prompts/README.md` and `rules/README.md` placeholders per design.md, and verify the tree matches the layout section
- [x] 1.2 Add `backend/pyproject.toml` (Python 3.12; FastAPI, uvicorn, pydantic v2, pydantic-settings if approved, openai, httpx; dev: pytest, pytest-asyncio, respx) and verify `pip install -e ".[dev]"` succeeds in a fresh venv
- [x] 1.3 Add the `conftest.py` network block and a probe test asserting that an external connect raises, and verify `pytest` runs and the probe passes

## 2. Configuration

- [x] 2.1 Implement `Settings` with LLM settings (`LLM_PROVIDER`, `VLLM_BASE_URL`, `VLLM_API_KEY`, `VLLM_MODEL`, `VLLM_MAX_CONTEXT_TOKENS`, `LLM_MAX_CONCURRENCY`) and the provider cross-field rules, and verify with tests for the env-over-.env, missing-model, fake-needs-nothing and too-small-context scenarios
- [x] 2.2 Add Jira settings (`JIRA_FLAVOR`, `JIRA_BASE_URL`, `JIRA_DEFAULT_PROJECT`, `JIRA_EMAIL`, `JIRA_API_TOKEN`, `JIRA_PAT`, `JIRA_STORY_POINTS_FIELD`, `JIRA_EPIC_LINK_FIELD`, `JIRA_ISSUE_TYPE_{EPIC,STORY,TASK,SPIKE,BUG,SUBTASK}` with defaults), and verify with tests for the invalid flavor, no-Jira startup, defaults, and Spike→Task mapping scenarios
- [x] 2.3 Make secrets `SecretStr` and aggregate errors into one message, and verify with tests that several invalid values are reported together and that a token's value never appears in the error text
- [x] 2.4 Write `.env.example` with every setting, placeholder values and a comment marking the to-be-confirmed items (model name, context window, issue type names, field IDs). Confirm `.env` is git-ignored, and verify with a test that compares the `Settings` fields against the `.env.example` keys

## 3. Backlog schema

- [x] 3.1 Implement `Subtask`, `Ticket`, `Epic` and `Backlog` with field descriptions and constraints, and verify with tests for each epic, ticket and sub-task scenario in `specs/backlog-schema`
- [x] 3.2 Add the unique-`local_id` validator, and verify with tests for the duplicate-ID failure and the missing-dependency-still-valid scenarios
- [x] 3.3 Add the synthetic `sample_prd.md` and `sample_backlog.json` fixtures (3 epics, tickets with sub-tasks, dependencies, open questions), and verify with the round-trip test and a JSON Schema export test that checks enums, the 120-character limit and the presence of every field description

## 4. LLM client seam

- [x] 4.1 Implement the `LLMClient` protocol, `LLMValidationError` and shared parse-and-validate helpers, and verify with tests for valid JSON, invalid fields (raw output retained) and non-JSON input
- [x] 4.2 Implement `FakeLLMClient` (ordered script, recorded calls, exhaustion error), and verify with tests for the ordered-responses, recorded-requests and script-exhausted scenarios
- [x] 4.3 Implement provider selection from `LLM_PROVIDER` (`vllm` raises "not implemented until M2" if invoked), and verify with a test that `fake` yields a `FakeLLMClient`

## 5. Service and docs

- [x] 5.1 Add the FastAPI app factory and `GET /api/health`, and verify with a `TestClient` test: 200, status `ok`, provider `fake`, model and Jira flavor reported, no secret values in the body, no outbound connection
- [x] 5.2 Add a README section on creating the venv, copying `.env.example`, running `uvicorn` and `pytest`, and the to-be-confirmed settings. Verify by running the documented commands as written
- [x] 5.3 Run the full suite and `openspec validate add-project-skeleton --strict`, and verify both pass

## Workflow follow-up

- After review and merge, archive the change with `openspec archive add-project-skeleton`.
