# backlog-proposal Specification

## Purpose

Turns pasted spec text into a draft backlog in two model passes (epics first, then tickets with sub-tasks per epic), so a tech lead can review and edit each stage before anything reaches Jira.

## Requirements

### Requirement: Epic proposal input
An epic proposal request SHALL take non-empty spec text, a Jira project key, and optional extra instructions. Blank spec text or a missing project key SHALL be rejected before the model is called.

#### Scenario: Blank spec rejected
- **WHEN** an epic proposal is requested with spec text containing only whitespace
- **THEN** the request fails with a validation error and no model call is made

### Requirement: Epic proposal output
Pass 1 SHALL return between 2 and 8 epics, each without tickets, plus the open questions the model found. The extra instructions SHALL be passed to the model.

#### Scenario: Epics proposed from a spec
- **WHEN** an epic proposal is requested for the sample PRD and the model returns 3 valid epics and 2 open questions
- **THEN** the response contains those 3 epics with no tickets, and the 2 open questions

#### Scenario: Too many epics
- **WHEN** the model returns 9 epics twice in a row
- **THEN** the request fails with an error stating that 2 to 8 epics are allowed

#### Scenario: Extra instructions reach the model
- **WHEN** an epic proposal is requested with extra instructions "mobile only, skip backend"
- **THEN** the request sent to the model contains that text

### Requirement: Ticket proposal per epic
Pass 2 SHALL take the spec text, project key, optional extra instructions, the epics after any TL edits, and any open questions so far. It SHALL make one model call per epic and return a backlog where each epic holds the tickets and sub-tasks proposed for it.

#### Scenario: Edited epics are respected
- **WHEN** the TL deleted one of 3 proposed epics and renamed another before requesting tickets
- **THEN** exactly 2 model calls are made and each one contains its epic's edited summary

#### Scenario: Other epics given as context
- **WHEN** tickets are requested for a backlog of 3 epics
- **THEN** each model call names its own epic as the target and lists the other epics' summaries as out of its scope

### Requirement: Bounded parallelism
Pass 2 model calls SHALL run concurrently, with at most `LLM_MAX_CONCURRENCY` calls in flight at once.

#### Scenario: Concurrency limit honoured
- **WHEN** tickets are requested for 6 epics with `LLM_MAX_CONCURRENCY=2`
- **THEN** no more than 2 model calls are in flight at any moment and all 6 complete

### Requirement: Retry once on invalid output
When a model response fails validation, the system SHALL retry that call exactly once, adding the invalid response and the validation errors to the conversation. If the retry also fails, the call SHALL fail with the validation errors and the last raw response.

#### Scenario: Invalid then valid
- **WHEN** the first response for an epic has a 130-character ticket summary and the retry is valid
- **THEN** the epic's tickets come from the retry, and the retry request contains the validation error text

#### Scenario: Invalid twice
- **WHEN** both responses for a call are invalid
- **THEN** that call fails, the error includes the validation messages and the last raw output, and exactly 2 model calls were made

### Requirement: Partial failure in pass 2
If pass 2 fails for some epics, either with invalid output after the retry or with the model unavailable, the system SHALL return the tickets for the epics that succeeded, leave the failed epics with no tickets, and report each failed epic's ID and error.

#### Scenario: One epic fails
- **WHEN** tickets are requested for 3 epics and the calls for epic E2 fail twice
- **THEN** E1 and E3 contain their tickets, E2 has none, and a failure entry for E2 includes its error

### Requirement: Regenerate tickets for selected epics
A ticket proposal request SHALL accept an optional subset of epic IDs. Only those epics SHALL be sent to the model, and all other epics SHALL be returned with their tickets unchanged.

#### Scenario: Retry a single failed epic
- **WHEN** tickets are requested with only epic E2 selected in a backlog where E1 and E3 already have tickets
- **THEN** exactly 1 model call is made, and E1 and E3 are returned unchanged

### Requirement: Deterministic local IDs
After each pass, the system SHALL assign epic IDs `E1…En` in order, ticket IDs `<epic>-T1…`, and sub-task IDs `<ticket>-S1…`. It SHALL rewrite `depends_on` entries that refer to renamed IDs and keep entries it cannot resolve unchanged.

#### Scenario: Model IDs normalized
- **WHEN** the model returns tickets with IDs "a" and "b" for epic E2, where "b" depends on "a"
- **THEN** the tickets become E2-T1 and E2-T2, and E2-T2 depends on E2-T1

#### Scenario: Unresolvable dependency kept
- **WHEN** a proposed ticket depends on "X-99", which matches no ticket in its response
- **THEN** the dependency "X-99" is kept unchanged

### Requirement: Open questions merged
The open questions from pass 1 and from every pass 2 call SHALL be merged in order of first appearance, with exact duplicates (ignoring case and surrounding whitespace) removed.

#### Scenario: Duplicate question across passes
- **WHEN** pass 1 returns "Which OCR provider?" and an epic's pass 2 returns "which OCR provider? " and "Support HEIC?"
- **THEN** the backlog's open questions are "Which OCR provider?" and "Support HEIC?"

### Requirement: Context window guard
Before each model call, the system SHALL estimate the prompt size. If the estimate plus `LLM_MAX_OUTPUT_TOKENS` exceeds `VLLM_MAX_CONTEXT_TOKENS`, the system SHALL reject the request without calling the model and report the estimated size and the limit.

#### Scenario: Spec too long
- **WHEN** an epic proposal is requested with spec text whose estimate exceeds the context window
- **THEN** the request fails with an error giving the estimate and the limit, and no model call is made

### Requirement: Proposal HTTP API
The service SHALL expose `POST /api/propose/epics` and `POST /api/propose/tickets` for the two passes. Apart from the provenance record, neither endpoint stores anything. Input validation errors SHALL return 422. Context-window rejections SHALL return 413. A pass 1 model failure SHALL return 502 with the validation errors or the transport error. A pass 2 response with failed epics SHALL still return 200, with the failures listed.

#### Scenario: Pass 1 over HTTP with the fake provider
- **WHEN** a client posts the sample PRD to `/api/propose/epics` with the fake provider scripted with valid epics
- **THEN** the response is 200 and contains the epics and open questions

#### Scenario: Pass 1 model failure over HTTP
- **WHEN** the scripted model output is invalid twice
- **THEN** the response is 502 and includes the validation messages

### Requirement: Developer CLI
A command-line entry point SHALL run both passes on a PRD file for a given project key and print the resulting backlog as JSON, with failures written to standard error.

#### Scenario: CLI with fake provider
- **WHEN** the CLI is run on the sample PRD with `LLM_PROVIDER=fake` and a scripted responses file
- **THEN** it prints a backlog JSON that validates against the backlog schema and exits with code 0

### Requirement: Proposal provenance
Every proposal call that returns a proposal (including a pass-2 result with failed epics) SHALL record:
- the pass (`epics` or `tickets`)
- the epic IDs requested, for pass 2
- the versions of `rules` and of the pass's prompt
- the model name
- the time
- the draft ID, when the request gives one

The response SHALL include the versions and model it used. A request rejected with an error records nothing. An unknown draft ID SHALL be rejected with 404 before any model call.

#### Scenario: Versions returned and recorded
- **WHEN** epics are proposed for draft D while rules are at version 4 and the epics prompt at version 2
- **THEN** the response reports rules version 4 and prompt version 2, and draft D lists a proposal record with those versions
