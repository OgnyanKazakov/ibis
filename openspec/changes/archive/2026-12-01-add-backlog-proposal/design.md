# Design

## Context

Milestone 1 is in place: `Settings`, the `Backlog` model, the `LLMClient` protocol with `parse_structured`, `FakeLLMClient`, and the network-blocked test suite (see `openspec/specs/`). The model is Qwen 3.8 27B on vLLM with a 32k context, and PRDs are medium-sized (~8–20k tokens). See proposal.md for scope and the delta specs for requirements.

## Goals / Non-Goals

**Goals:**
- Keep all orchestration (retry, concurrency, ID normalization, merging) in plain, deterministic Python, testable with the fake client.
- Make the vLLM client a thin adapter, so swapping models or servers is configuration only.
- Make prompt and rule content easy for architects to edit now (files) and later (M4 Settings, versioned in SQLite) without touching the orchestration code.

**Non-Goals:**
- No draft storage. The endpoints are stateless, and the TL's edits travel in the request body until M4 adds persistence.
- No cross-epic dependency proposals (see Decisions).
- No streaming responses or progress events. The UI shows a spinner. Per-epic progress can come in M4 if needed.

## Decisions

### Module layout
```
spec2backlog/
  llm/vllm.py            # VLLMClient (AsyncOpenAI → vLLM), ModelUnavailableError
  proposal/
    responses.py         # EpicDraft, EpicsResponse(2–8 epics), TicketsResponse
    templates.py         # load + render prompts/rules, placeholder checks
    budget.py            # token estimate + context guard
    service.py           # propose_epics(), propose_tickets(): retry, semaphore, merge
    ids.py               # deterministic renumbering + depends_on remap
  api/propose.py         # FastAPI router
  cli.py                 # python -m spec2backlog.cli propose PRD.md --project KEY
```
The `proposal` service depends only on the `LLMClient` protocol, never on `VLLMClient` directly.

### Per-pass response models
- Pass 1 uses `EpicsResponse { epics: list[EpicDraft] (min 2, max 8), open_questions }`, where `EpicDraft` is `Epic` without `tickets`. Pass 2 uses `TicketsResponse { tickets: list[Ticket], open_questions }`.
- Both reuse M1's field definitions, so descriptions and limits stay in one place. The service assembles the results into a `Backlog`.
- *Alternative:* ask for a whole `Backlog` in pass 2. Rejected because it gives the model a chance to rewrite other epics.

### Retry lives in the service, not the client
- `_call_with_retry(messages, schema)` catches `LLMValidationError` once. It appends `{"role": "assistant", "content": raw}` and a user message listing the errors ("Your JSON failed validation: … Return corrected JSON only."), then calls again.
- `ModelUnavailableError` is not retried, because transport problems usually need a human (box down, wrong URL). This matches PROJECT_GOAL §5.2.

### vLLM client
- `AsyncOpenAI(base_url, api_key, timeout, max_retries=0)`. The `chat.completions.create` call sends `model`, `messages`, `temperature`, `max_tokens`, and `response_format={"type": "json_schema", "json_schema": {"name": schema.__name__, "schema": schema.model_json_schema(), "strict": True}}`.
- It also sends `extra_body={"chat_template_kwargs": {"enable_thinking": settings.vllm_enable_thinking}}`. Qwen3-family templates otherwise emit reasoning, which wastes tokens and can conflict with constrained JSON.
- `finish_reason == "length"` raises `ModelUnavailableError` (truncation) instead of failing as a JSON parse error.
- `openai.APIConnectionError`, `APITimeoutError` and `APIStatusError` are mapped to `ModelUnavailableError(base_url, status)`, never including headers.
- Tests mock `POST {base}/chat/completions` with `respx`, which works because the openai SDK uses httpx.

### Prompt rendering
- Templates use `{{name}}` placeholders rendered by a tiny regex function, not Jinja (no new dependency, and no logic in templates).
- Unknown placeholders and leftover `{{` raise errors. Files are read on every call: they are small, and this lets edits apply live.
- The spec text always goes in the user message (`<spec>…</spec>`), so text in the spec can never be treated as a placeholder or change the system prompt.
- `{{schema}}` renders `model_json_schema()` as indented JSON. `{{other_epics}}` lists the other epics' IDs and summaries so the model keeps out of their scope.
- A `TemplateSource` protocol (file-based now) is the seam where M4 swaps in versioned SQLite content.

### Prompt content source
- Fetch Atlassian's spec-to-backlog skill from `github.com/atlassian/atlassian-mcp-server` (public, Apache-2.0) during implementation.
- Adapt its breakdown guidance (pasted text instead of a Confluence page, JSON-only output, our rules via `{{rules}}`) and keep an attribution header in each prompt file.
- Add a `NOTICE` file at the repo root.

### Deterministic IDs
- After pass 1, epics are renumbered `E1…En`.
- After each pass 2 call, tickets become `<epic>-T<i>` and sub-tasks `<ticket>-S<j>`. A per-call old→new map rewrites `depends_on`. Unmatched references are kept, so M5 warnings can flag them.
- **Cross-epic dependencies:** pass 2 calls run in parallel, so a call cannot know another epic's ticket IDs. We don't ask the model for them. The TL adds cross-epic links in the review UI.
- *Alternative:* a third "link" pass. Deferred until the eval (M6) shows it's needed.

### Context guard
- Estimate tokens as `ceil(chars / 3.2)`. This is deliberately conservative for English and code-heavy specs, and needs no tokenizer dependency.
- Reject when `estimate(system + user) + LLM_MAX_OUTPUT_TOKENS > VLLM_MAX_CONTEXT_TOKENS`.
- *Alternative:* the exact count from vLLM's `/tokenize` endpoint. Rejected because it costs an extra round-trip per call. We can revisit if the estimate proves too loose.

### Concurrency
An `asyncio.Semaphore(LLM_MAX_CONCURRENCY)` wraps each pass 2 epic task, run with `asyncio.gather(..., return_exceptions=True)`. Results are collected per epic, so one failure never cancels the others.

## Risks / Trade-offs

- [vLLM's structured-output backend may not support some JSON Schema keywords (`maxLength`, `minItems`, `maxItems`)] → The keywords stay in the schema. If unsupported they are ignored or the server falls back to another backend, and Pydantic validation plus the retry still enforce them. The README documents the server-side `--guided-decoding-backend` option.
- [The 3.2 chars-per-token estimate is conservative, so it could reject PRDs that would actually fit] → The error shows both numbers, and `VLLM_MAX_CONTEXT_TOKENS` / `LLM_MAX_OUTPUT_TOKENS` are tunable.
- [Sending the full spec to every pass 2 call multiplies prompt tokens by the number of epics] → This is acceptable on our own box with a medium PRD. Sending only the relevant excerpt per epic is an M6 tuning option.
- [Qwen thinking mode left on by a server default] → We explicitly send `enable_thinking=false`. The setting can flip it if quality turns out better with thinking on.
- [The prompts can't be quality-tested without real PRDs] → The structure is unit-tested now. Quality tuning is M6, and the CLI makes ad-hoc checks against the real box easy.
