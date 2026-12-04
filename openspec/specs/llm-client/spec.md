# llm-client Specification

## Purpose

Defines how the system asks a language model for a structured, schema-validated response, and provides a fake provider so the whole system can run and be tested offline and deterministically.

## Requirements

### Requirement: Structured response contract
A structured LLM request SHALL take a list of chat messages and a target schema, and SHALL return either a value that validates against that schema or a validation error that includes the model's raw output and the validation messages. The model SHALL NOT be given any tools.

#### Scenario: Valid response is returned as typed data
- **WHEN** a structured request targets the backlog schema and the provider returns valid backlog JSON
- **THEN** the caller receives a validated backlog

#### Scenario: Invalid response is reported, not passed on
- **WHEN** the provider returns JSON in which a ticket's summary is longer than 120 characters
- **THEN** the caller receives a validation error that contains the raw output and identifies the failing field

#### Scenario: Non-JSON response
- **WHEN** the provider returns text that is not JSON
- **THEN** the caller receives a validation error that contains the raw output

### Requirement: Selectable provider
The active provider SHALL be chosen by the `LLM_PROVIDER` setting, without code changes.

#### Scenario: Fake provider selected
- **WHEN** the service runs with `LLM_PROVIDER=fake`
- **THEN** structured requests are served by the fake provider

### Requirement: Deterministic fake provider
The fake provider SHALL return pre-scripted responses in the order they were scripted, SHALL record every request it receives (messages and target schema), and SHALL make no network calls. When no scripted response remains, it SHALL fail with a clear error instead of producing output.

#### Scenario: Scripted responses in order
- **WHEN** the fake provider is scripted with an invalid response followed by a valid one and receives two requests
- **THEN** the first request yields a validation error and the second yields validated data

#### Scenario: Requests are recorded
- **WHEN** a test sends a structured request through the fake provider
- **THEN** the test can inspect the exact messages and the target schema that were sent

#### Scenario: Script exhausted
- **WHEN** the fake provider receives more requests than it has scripted responses
- **THEN** the extra request fails with an error stating that no scripted response remains

### Requirement: Tests run without network access
The automated test suite SHALL fail any test that attempts a real outbound network connection.

#### Scenario: Accidental real call
- **WHEN** a test attempts to open a connection to an external host
- **THEN** that test fails with an error identifying the blocked connection

### Requirement: vLLM provider uses enforced structured output
With `LLM_PROVIDER=vllm`, structured requests SHALL go to `VLLM_BASE_URL` using the OpenAI-compatible chat completions API. The request SHALL carry `VLLM_MODEL`, the API key, and a `json_schema` response format built from the target schema with strict mode on. The request SHALL NOT carry tools or a tool choice.

#### Scenario: Request shape
- **WHEN** a structured request for the backlog schema is sent with the vLLM provider against a mocked server
- **THEN** the mocked server receives the configured model, a `json_schema` response format containing the backlog schema, the bearer API key, and no `tools` field

#### Scenario: Valid completion
- **WHEN** the mocked server returns a completion whose content is valid backlog JSON
- **THEN** the caller receives a validated backlog

#### Scenario: Invalid completion
- **WHEN** the mocked server returns content that fails schema validation
- **THEN** the caller receives a validation error that contains that content

### Requirement: Generation settings are applied
The vLLM provider SHALL send `LLM_TEMPERATURE` and `LLM_MAX_OUTPUT_TOKENS` with each request, apply `LLM_TIMEOUT_SECONDS` as the request timeout, and pass `VLLM_ENABLE_THINKING` to the model's chat template.

#### Scenario: Thinking disabled by default
- **WHEN** a structured request is sent with default settings
- **THEN** the request disables thinking in the chat template options and carries the default temperature and maximum output tokens

### Requirement: Transport failures are distinct from invalid output
Connection errors, timeouts, HTTP error statuses and a truncated completion (finish reason "length") SHALL be reported as a model-unavailable error, not as a validation error, and SHALL NOT trigger the validation retry. The error SHALL NOT include the API key.

#### Scenario: Server unreachable
- **WHEN** the mocked server refuses the connection
- **THEN** the caller receives a model-unavailable error naming the base URL, without the API key

#### Scenario: Truncated output
- **WHEN** the mocked server returns a completion with finish reason "length"
- **THEN** the caller receives a model-unavailable error that suggests raising `LLM_MAX_OUTPUT_TOKENS`

### Requirement: Scripted fake model for a running service
When `LLM_PROVIDER=fake` and `LLM_FAKE_SCRIPT` names a JSON file, the service SHALL answer:
- epic proposals from the file's `epics` list, in order
- ticket proposals from the file's `tickets` lists, keyed by the target epic ID, in order

The answers SHALL pass through the same validation as real model output. When the matching list is used up, the request SHALL fail as "model unavailable". The file SHALL be read once at startup.

#### Scenario: Ticket answers by epic
- **WHEN** the script has ticket answers for E1 and E2, and tickets are requested for E2 then E1
- **THEN** E2 gets the E2 answer and E1 gets the E1 answer

#### Scenario: Script used up
- **WHEN** the script has one epics answer and epics are proposed twice
- **THEN** the second request answers 502 with error `model_unavailable`
