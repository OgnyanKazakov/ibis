# backend-service Specification

## Purpose

Defines how the backend service is configured from its environment, how it treats secrets, and how operators can check that it is running.

## Requirements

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

### Requirement: Generation settings
The service SHALL accept `LLM_TEMPERATURE` (0 to 2, default 0.2), `LLM_MAX_OUTPUT_TOKENS` (a positive integer smaller than `VLLM_MAX_CONTEXT_TOKENS`, default 8192), `LLM_TIMEOUT_SECONDS` (positive, default 180) and `VLLM_ENABLE_THINKING` (boolean, default false). Invalid values SHALL fail startup like other settings.

#### Scenario: Defaults
- **WHEN** the service starts with none of these variables set
- **THEN** temperature is 0.2, maximum output tokens is 8192, the timeout is 180 seconds, and thinking is disabled

#### Scenario: Output budget larger than context
- **WHEN** the service starts with `LLM_MAX_OUTPUT_TOKENS=40000` and `VLLM_MAX_CONTEXT_TOKENS=32768`
- **THEN** startup fails with a message naming `LLM_MAX_OUTPUT_TOKENS`

### Requirement: Jira creation settings
The service SHALL accept:
- `JIRA_EPIC_NAME_FIELD`: the Data Center "Epic Name" custom field ID. Optional; it is a to-confirm value.
- `JIRA_LINK_TYPE`: the issue link type used for dependencies. Default `Blocks`.
- `DATABASE_PATH`: the SQLite file for run records. Default `data/spec2backlog.db`, relative to the working directory. Its parent directory is created when needed.

#### Scenario: Defaults
- **WHEN** the service starts without these variables
- **THEN** the link type is `Blocks`, the database path is `data/spec2backlog.db`, and no Epic Name field is set

#### Scenario: Database directory created
- **WHEN** the service starts with `DATABASE_PATH` pointing into a directory that does not exist
- **THEN** the directory is created and run records are stored there

### Requirement: Built UI served by the backend
The service SHALL accept an optional `FRONTEND_DIST_DIR` naming a built UI folder. When it is set, the service SHALL serve that folder's files, and serve its `index.html` for any other path outside `/api`. Unknown `/api` paths SHALL still return 404 JSON. A configured folder without `index.html` SHALL fail startup with a message naming the setting.

#### Scenario: Client-side route reload
- **WHEN** `FRONTEND_DIST_DIR` points to a built UI and the browser requests `/drafts/abc`
- **THEN** the response is 200 with the UI's `index.html`

#### Scenario: Unknown API path
- **WHEN** a client requests `/api/nope` with `FRONTEND_DIST_DIR` set
- **THEN** the response is 404 and is not the UI's `index.html`

#### Scenario: Not set
- **WHEN** the service starts without `FRONTEND_DIST_DIR`
- **THEN** only `/api` routes are served

#### Scenario: Missing build
- **WHEN** `FRONTEND_DIST_DIR` points to a folder without `index.html`
- **THEN** startup fails with a message naming `FRONTEND_DIST_DIR`

### Requirement: Jira mapping variables only seed
`JIRA_ISSUE_TYPE_*`, `JIRA_STORY_POINTS_FIELD`, `JIRA_EPIC_LINK_FIELD`, `JIRA_EPIC_NAME_FIELD` and `JIRA_LINK_TYPE` SHALL be used only to seed version 1 of the Jira mapping. Afterwards the active mapping SHALL win. At startup, the service SHALL log a warning naming each of these variables whose value differs from the active mapping, without printing any secret.

#### Scenario: Variable changed after seeding
- **WHEN** the mapping was seeded with Spike "Spike", and the service restarts with `JIRA_ISSUE_TYPE_SPIKE=Task`
- **THEN** the active Spike type is still "Spike", and the startup log warns that `JIRA_ISSUE_TYPE_SPIKE` differs from the active mapping and should be changed in Settings

### Requirement: Logging and seed content settings
The service SHALL accept:
- `LOG_LEVEL`: default `INFO`.
- `LOG_FORMAT`: `text` or `json`, default `text`.
- `SEED_CONTENT_DIR`: the folder that holds `prompts/` and `rules/` for seeding. It defaults to the repository root when running from source.

Invalid values SHALL fail startup naming the setting.

#### Scenario: Invalid log format
- **WHEN** the service starts with `LOG_FORMAT=xml`
- **THEN** startup fails with a message naming `LOG_FORMAT` and the allowed values

#### Scenario: Seed folder in an image
- **WHEN** the service starts on an empty database with `SEED_CONTENT_DIR=/app`, and `/app/rules/breakdown.md` exists
- **THEN** the rules are seeded from `/app/rules/breakdown.md`

### Requirement: Fake model script setting
The service SHALL accept `LLM_FAKE_SCRIPT`, the path of a JSON file with `epics` and `tickets` answers. It is used only when `LLM_PROVIDER=fake`. A missing file or malformed JSON SHALL fail startup naming the setting.

#### Scenario: Malformed script
- **WHEN** the service starts with `LLM_PROVIDER=fake` and `LLM_FAKE_SCRIPT` pointing to a file that is not valid JSON
- **THEN** startup fails with a message naming `LLM_FAKE_SCRIPT`
