# Tasks

## 1. Settings

- [x] 1.1 Add `LLM_TEMPERATURE`, `LLM_MAX_OUTPUT_TOKENS`, `LLM_TIMEOUT_SECONDS` and `VLLM_ENABLE_THINKING` with defaults and range checks (output budget below the context window). Add them to `.env.example` and the README table, and verify with tests for the defaults and the oversized-output-budget scenario, with the `.env.example` completeness test still passing

## 2. vLLM client

- [x] 2.1 Implement `VLLMClient.complete_structured` (json_schema strict response format, no tools, model, temperature, max tokens, thinking flag, timeout) and wire it into `create_llm_client`. Verify with respx tests for the request shape, a valid completion, an invalid completion, and the thinking-disabled default
- [x] 2.2 Add `ModelUnavailableError` mapping for connection errors, timeouts, HTTP error statuses and `finish_reason=length`, and verify with respx tests that the API key never appears in the error and that truncation suggests `LLM_MAX_OUTPUT_TOKENS`

## 3. Prompt templates and rules

- [x] 3.1 Implement the template loader and renderer (`{{rules}}`, `{{schema}}`, `{{extra_instructions}}`, `{{epic}}`, `{{other_epics}}`; errors for unknown placeholders, leftovers and missing files; spec text sent as a separate user message; re-read on every call), and verify with tests for each prompt-templates scenario, including spec text containing braces
- [x] 3.2 Fetch Atlassian's spec-to-backlog skill (public, Apache-2.0), write `prompts/epics.md` and `prompts/tickets.md` adapted for pasted text and JSON-only output with attribution headers, and add `NOTICE`. Verify with a test that each shipped prompt has the JSON-only and open-questions instructions, `{{rules}}`, `{{schema}}` and the attribution
- [x] 3.3 Write `rules/breakdown.md` with the seed team conventions, and verify with a test for the 8-point limit and the Task, Spike and sub-task conventions

## 4. Proposal service

- [x] 4.1 Add the `EpicDraft`, `EpicsResponse` (2–8 epics) and `TicketsResponse` models reusing the M1 field definitions, and verify with tests that 1 and 9 epics are rejected and that field descriptions carry over
- [x] 4.2 Implement the deterministic ID renumbering and `depends_on` remap, and verify with tests for the normalization and unresolvable-dependency scenarios
- [x] 4.3 Implement the context-window guard, and verify with a test that an oversized spec is rejected with the estimate and limit before any call (the fake client records zero calls)
- [x] 4.4 Implement `propose_epics` with input checks and retry-once, and verify with fake-client tests for blank spec, epics proposed, too many epics twice, extra instructions reaching the model, invalid-then-valid (the retry contains the error text) and invalid-twice (exactly 2 calls)
- [x] 4.5 Implement `propose_tickets` (one call per epic, semaphore, partial failure, selected-epic regeneration, open-question merge), and verify with fake-client tests for edited epics, other-epics context, the concurrency limit (an instrumented fake tracks peak in-flight calls), one failing epic, single-epic regeneration and duplicate-question merging

## 5. API and CLI

- [x] 5.1 Add the `POST /api/propose/epics` and `POST /api/propose/tickets` routes with the 422/413/502 mapping and a 200-with-failures response, and verify with TestClient tests using the fake provider for success, a 502 on invalid-twice, a 413 on oversized input, and a partial-failure body
- [x] 5.2 Add the `spec2backlog.cli propose` command (PRD file, `--project`, `--instructions`, and a `--fake-responses` JSON file for the fake provider), and verify with a test that runs it on the sample PRD and validates the printed backlog with exit code 0
- [x] 5.3 Update the README with the propose endpoints, the CLI usage against the real vLLM box, and the vLLM structured-output backend note, and verify the documented fake-provider CLI command runs as written

## 6. Integration check

- [x] 6.1 Run an end-to-end test through both API endpoints using the fake provider and the sample PRD: pass 1, edit (drop an epic), then pass 2, and check that the result validates as a `Backlog` with normalized IDs and merged questions. Then run the full suite and `openspec validate add-backlog-proposal --strict`, and verify all pass

## Workflow follow-up

- Deferred to the target environment (the vLLM box isn't reachable from the dev machine): run the CLI against the real vLLM box with a synthetic PRD to confirm the request is accepted (model name, structured output, thinking flag).
- After review, archive the change with `openspec archive add-backlog-proposal`.
