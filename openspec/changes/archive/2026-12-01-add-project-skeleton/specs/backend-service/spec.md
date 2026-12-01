# Spec Delta

## Purpose

Defines how the backend service is configured from its environment, how it treats secrets, and how operators can check that it is running.

## ADDED Requirements

### Requirement: Configuration from environment
The service SHALL read its configuration from environment variables and, when present, from a `.env` file in its working directory. Environment variables take precedence over the `.env` file.

#### Scenario: Environment overrides .env
- **WHEN** `.env` sets `VLLM_MODEL=a` and the process environment sets `VLLM_MODEL=b`
- **THEN** the service uses model `b`

### Requirement: LLM settings
The service SHALL accept `LLM_PROVIDER` (`vllm` or `fake`, default `vllm`), `VLLM_BASE_URL`, `VLLM_API_KEY`, `VLLM_MODEL` and `LLM_MAX_CONCURRENCY` (a positive integer, default 4). When the provider is `vllm`, `VLLM_BASE_URL` and `VLLM_MODEL` are required.

#### Scenario: Swapping the model without code changes
- **WHEN** the service starts with a different `VLLM_BASE_URL` and `VLLM_MODEL`
- **THEN** it reports and uses the new values with no code change

#### Scenario: Missing model for vLLM provider
- **WHEN** the service starts with `LLM_PROVIDER=vllm` and no `VLLM_MODEL`
- **THEN** startup fails with a message naming `VLLM_MODEL`

#### Scenario: Fake provider needs no vLLM settings
- **WHEN** the service starts with `LLM_PROVIDER=fake` and no `VLLM_*` variables
- **THEN** startup succeeds

### Requirement: Jira settings
The service SHALL accept `JIRA_FLAVOR` (`cloud` or `datacenter`), `JIRA_BASE_URL`, `JIRA_DEFAULT_PROJECT`, Cloud credentials (`JIRA_EMAIL`, `JIRA_API_TOKEN`), a Data Center credential (`JIRA_PAT`), and the optional field IDs `JIRA_STORY_POINTS_FIELD` and `JIRA_EPIC_LINK_FIELD`. Jira settings SHALL NOT be required for the service to start.

#### Scenario: Invalid Jira flavor
- **WHEN** the service starts with `JIRA_FLAVOR=server`
- **THEN** startup fails with a message listing the allowed values

#### Scenario: Starting without Jira configured
- **WHEN** the service starts with no `JIRA_*` variables
- **THEN** startup succeeds

### Requirement: Unconfirmed environment facts are settings
Facts about the target environment that are not yet confirmed SHALL be settings with defaults, not values in code. These are: the model's context window `VLLM_MAX_CONTEXT_TOKENS` (default 32768), and the Jira issue type names `JIRA_ISSUE_TYPE_EPIC` (default `Epic`), `JIRA_ISSUE_TYPE_STORY` (`Story`), `JIRA_ISSUE_TYPE_TASK` (`Task`), `JIRA_ISSUE_TYPE_SPIKE` (`Spike`), `JIRA_ISSUE_TYPE_BUG` (`Bug`) and `JIRA_ISSUE_TYPE_SUBTASK` (`Sub-task`).

#### Scenario: Defaults apply when unset
- **WHEN** the service starts without any `JIRA_ISSUE_TYPE_*` or `VLLM_MAX_CONTEXT_TOKENS` variables
- **THEN** the effective settings equal the documented defaults

#### Scenario: Mapping Spike to Task
- **WHEN** the service starts with `JIRA_ISSUE_TYPE_SPIKE=Task`
- **THEN** the effective Jira issue type name for Spike tickets is `Task`

#### Scenario: Too-small context window
- **WHEN** the service starts with `VLLM_MAX_CONTEXT_TOKENS=1000`
- **THEN** startup fails with a message naming `VLLM_MAX_CONTEXT_TOKENS` and the minimum of 8192

### Requirement: Invalid configuration fails fast
When any configured value is malformed, the service SHALL refuse to start and report every invalid setting by name in a single message.

#### Scenario: Several invalid values
- **WHEN** the service starts with `LLM_MAX_CONCURRENCY=0` and `JIRA_FLAVOR=server`
- **THEN** startup fails and the message names both settings

### Requirement: Secrets are never exposed
API keys, tokens and PATs SHALL NOT appear in health responses, error messages or log output.

#### Scenario: Secret absent from startup error
- **WHEN** startup fails because of an invalid setting while `JIRA_API_TOKEN` is set
- **THEN** the error output does not contain the token's value

### Requirement: Health endpoint
The service SHALL expose `GET /api/health`, which returns HTTP 200 with status `ok`, the active LLM provider, the configured model name, and the configured Jira flavor (or none). It SHALL NOT contact vLLM or Jira to produce this response.

#### Scenario: Health check with fake provider
- **WHEN** a client calls `GET /api/health` on a service started with `LLM_PROVIDER=fake`
- **THEN** the response is 200 with status `ok` and provider `fake`, and no outbound network request is made

### Requirement: Example configuration is documented
The repository SHALL contain a `.env.example` that lists every supported setting with placeholder values, and real `.env` files SHALL be ignored by git.

#### Scenario: Every setting is in the example
- **WHEN** the supported settings are compared with the keys in `.env.example`
- **THEN** every supported setting appears in `.env.example`
