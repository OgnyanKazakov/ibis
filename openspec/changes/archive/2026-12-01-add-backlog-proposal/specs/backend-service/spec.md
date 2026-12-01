# Spec Delta

## ADDED Requirements

### Requirement: Generation settings
The service SHALL accept `LLM_TEMPERATURE` (0 to 2, default 0.2), `LLM_MAX_OUTPUT_TOKENS` (a positive integer smaller than `VLLM_MAX_CONTEXT_TOKENS`, default 8192), `LLM_TIMEOUT_SECONDS` (positive, default 180) and `VLLM_ENABLE_THINKING` (boolean, default false). Invalid values SHALL fail startup like other settings.

#### Scenario: Defaults
- **WHEN** the service starts with none of these variables set
- **THEN** temperature is 0.2, maximum output tokens is 8192, the timeout is 180 seconds, and thinking is disabled

#### Scenario: Output budget larger than context
- **WHEN** the service starts with `LLM_MAX_OUTPUT_TOKENS=40000` and `VLLM_MAX_CONTEXT_TOKENS=32768`
- **THEN** startup fails with a message naming `LLM_MAX_OUTPUT_TOKENS`
