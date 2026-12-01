# Spec Delta

## ADDED Requirements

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
