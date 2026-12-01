# Proposal

## Why

Milestone 1 gave us the backlog schema and a fake model client, but nothing produces a backlog yet. Milestone 2 (PROJECT_GOAL.md §12) connects the real vLLM server and implements the two-pass proposal, so a TL's PRD becomes a schema-valid draft backlog. This is also the first point where we can see breakdown quality and tune prompts. The UI (M4) and Jira creation (M3) both depend on this output.

## What Changes

- A real vLLM provider for the existing LLM client contract. It uses the OpenAI-compatible API with enforced JSON-schema structured output and never uses tools or tool-calling.
- **Pass 1 (epics):** from the spec text, project key and optional extra instructions, the model proposes 2–8 epics plus open questions.
- **Pass 2 (tickets):** for each epic the TL keeps, one model call proposes its tickets with nested sub-tasks. The calls run in parallel up to `LLM_MAX_CONCURRENCY`. One epic failing does not lose the others, and a single epic can be regenerated.
- **Retry once:** a response that fails validation is retried once with the validation errors appended. If it fails again, the error is returned to the caller with the details.
- **Deterministic post-processing:** ticket and sub-task IDs are normalized to `E<n>-T<n>-S<n>` with `depends_on` remapped, and open questions from all passes are merged without duplicates.
- **Input size guard:** a request whose prompt cannot fit the configured context window is rejected before calling the model.
- **Prompt and rule files:** `prompts/epics.md` and `prompts/tickets.md` are based on Atlassian's Apache-2.0 spec-to-backlog skill (attributed) and adapted to pasted text and JSON output. They are filled in from the seed breakdown rules in `rules/breakdown.md` and the schema's field descriptions.
- **API:** `POST /api/propose/epics` and `POST /api/propose/tickets`. Both are stateless; drafts are saved in a later milestone.
- **New generation settings:** temperature, maximum output tokens, request timeout, and a switch for Qwen thinking mode.
- **Developer CLI:** runs both passes on a PRD file and prints the backlog JSON, for manual checks against the real vLLM box before the UI exists.

Out of scope: Jira (M3), the UI, draft persistence and the Settings versioning of prompts and rules (M4), review warnings (M5), and evaluation on real PRDs (M6).

## Capabilities

### New Capabilities
- `backlog-proposal`: the two-pass process that turns spec text into a draft backlog, covering inputs, outputs, retry, concurrency, partial failure, ID normalization and size limits.
- `prompt-templates`: the prompt and breakdown-rule files that steer the model, what they must contain, and how they are filled in.

### Modified Capabilities
- `llm-client`: adds the real vLLM provider (enforced structured output, no tools, transport errors are distinct from validation errors).
- `backend-service`: adds the generation settings (`LLM_TEMPERATURE`, `LLM_MAX_OUTPUT_TOKENS`, `LLM_TIMEOUT_SECONDS`, `VLLM_ENABLE_THINKING`).

## Impact

- Code: `backend/src/spec2backlog/llm/vllm.py`, a new `proposal/` package, API routes, a CLI module, settings additions, and `.env.example` and README updates.
- Content: `prompts/epics.md`, `prompts/tickets.md`, `rules/breakdown.md`, and an attribution/NOTICE entry for the Apache-2.0 source.
- Dependencies: none new. It uses `openai` (already installed) and `respx` for tests that mock the vLLM HTTP API.
- External systems: none in tests. Manual CLI runs call the vLLM box only.
