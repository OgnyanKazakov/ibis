# observability Specification

## Purpose

Makes the service diagnosable on the target machine: request and event logs with request IDs, structured output on demand, a strict rule about what may never be logged, and traceable reports of unexpected errors.

## Requirements

### Requirement: Request logging with request IDs
Every API request SHALL produce one log line with the method, path, status code, duration in milliseconds and a request ID. The request ID SHALL be taken from an incoming `X-Request-ID` header of at most 64 characters (letters, digits, `-` and `_`), or generated otherwise. It SHALL be returned in the response's `X-Request-ID` header. Requests for UI files SHALL NOT be logged at INFO.

#### Scenario: Request ID echoed
- **WHEN** a client calls `GET /api/health` with `X-Request-ID: abc-123`
- **THEN** the response has `X-Request-ID: abc-123`, and a log line contains `GET /api/health`, status 200 and `abc-123`

### Requirement: Event logging
The service SHALL log, with the request ID when there is one:
- each proposal: its pass, epic count, duration and number of failed epics
- each Jira run's start, every created Jira key with its local ID, a failure with its message, and its end status
- each Settings save or restore: document, new version and author
- each draft creation and deletion

#### Scenario: Run events
- **WHEN** a run creates 16 items against a mocked Jira
- **THEN** the log has one start line, 16 lines that each pair a local ID with its key, and one line with status `completed`

### Requirement: Nothing sensitive in logs
Log output SHALL NOT contain API keys, tokens or PATs, the PRD text, prompts, model output, or issue descriptions and acceptance criteria.

#### Scenario: A full flow logs no content
- **WHEN** a draft with a PRD containing the marker "PRD-MARKER-123" is proposed and created in Jira while a Jira token is set
- **THEN** no log line contains "PRD-MARKER-123", the token's value, or any ticket description

### Requirement: Log format and level
`LOG_LEVEL` (`DEBUG`, `INFO`, `WARNING` or `ERROR`; default `INFO`) SHALL set the minimum level. `LOG_FORMAT` SHALL be `text` (default, one readable line per event) or `json` (one JSON object per line, with `time`, `level`, `logger`, `message` and `request_id`, plus the event's fields).

#### Scenario: JSON logs
- **WHEN** the service runs with `LOG_FORMAT=json` and serves a request
- **THEN** each log line parses as JSON and the request line has `request_id`, `status` and `duration_ms`

### Requirement: Unexpected errors are reported with a reference
An unhandled exception in an API request SHALL return 500 with `{"error": "internal_error", "message": "Unexpected server error", "request_id": …}`, and SHALL log the traceback at ERROR with that request ID. The response SHALL NOT include the exception text.

#### Scenario: Crash in a handler
- **WHEN** a request hits a bug that raises `RuntimeError("secret detail")`
- **THEN** the response is 500 JSON with a request ID and without "secret detail", and the log has the traceback with the same request ID
