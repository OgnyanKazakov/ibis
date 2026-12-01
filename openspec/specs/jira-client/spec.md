# jira-client Specification

## Purpose

Defines how the system talks to Jira Cloud and Jira Data Center through one interface: authentication, the operations the tool needs, rate limits, and secret-free error reporting.

## Requirements

### Requirement: Flavor-specific authentication
With `JIRA_FLAVOR=cloud`, requests SHALL use HTTP Basic authentication with `JIRA_EMAIL` and `JIRA_API_TOKEN`. With `JIRA_FLAVOR=datacenter`, requests SHALL use a Bearer token from `JIRA_PAT`. All requests SHALL go to `JIRA_BASE_URL` using REST API version 2.

#### Scenario: Cloud authentication
- **WHEN** a request is made with flavor `cloud`
- **THEN** it carries a Basic authorization header built from the email and API token, and its path starts with `/rest/api/2/`

#### Scenario: Data Center authentication
- **WHEN** a request is made with flavor `datacenter`
- **THEN** it carries `Authorization: Bearer <PAT>`

### Requirement: Jira configuration checked on first use
When a Jira operation is requested, the system SHALL verify that `JIRA_FLAVOR`, `JIRA_BASE_URL` and the selected flavor's credentials are set. If any are missing, the operation SHALL fail without contacting Jira, with an error naming every missing setting.

#### Scenario: Cloud token missing
- **WHEN** projects are listed with flavor `cloud`, an email set, and no `JIRA_API_TOKEN`
- **THEN** the operation fails with an error naming `JIRA_API_TOKEN`, and no HTTP request is made

### Requirement: Required operations
The client SHALL support:
- listing the projects the account can create issues in (key and name)
- reading a project's available issue type names
- creating an issue and returning its key
- creating an issue link of a named type between two issue keys
- finding a project's issues that carry a given label (key, summary, and links)

#### Scenario: List projects
- **WHEN** Jira returns two projects
- **THEN** the client returns both with their keys and names

#### Scenario: Create issue returns key
- **WHEN** an issue is created and Jira responds 201 with key "EXP-12"
- **THEN** the client returns "EXP-12"

#### Scenario: Search by label
- **WHEN** issues labelled `s2b-1a2b3c4d` are requested for project EXP
- **THEN** the client sends a JQL search for that project and label, and returns the matching keys and summaries

### Requirement: Rate limits honoured
When Jira responds 429, or 503 with a `Retry-After` header, the client SHALL wait the indicated time (at most 30 seconds) and retry, at most 3 times. It SHALL NOT retry other errors.

#### Scenario: Rate limited once
- **WHEN** the first create request gets 429 with `Retry-After: 1` and the second gets 201
- **THEN** the issue is created once and its key is returned

#### Scenario: Validation error not retried
- **WHEN** a create request gets 400
- **THEN** exactly one request is made and an error is raised

### Requirement: Errors are reported without secrets
Jira error responses SHALL be raised as errors that include the HTTP status, the operation, and Jira's error messages (`errorMessages` and per-field `errors`). Connection failures and timeouts SHALL be reported as Jira-unavailable. No error SHALL contain the API token or PAT.

#### Scenario: Field error surfaced
- **WHEN** Jira responds 400 with `{"errors": {"customfield_10011": "Epic Name is required."}}`
- **THEN** the raised error contains "customfield_10011" and "Epic Name is required."

#### Scenario: Jira unreachable
- **WHEN** the connection to Jira fails
- **THEN** a Jira-unavailable error naming the base URL is raised, without credentials
