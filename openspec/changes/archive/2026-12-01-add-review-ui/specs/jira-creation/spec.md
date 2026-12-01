# Spec Delta

## MODIFIED Requirements

### Requirement: Jira HTTP API
The service SHALL expose these endpoints:
- `GET /api/jira/projects`: the project list.
- `POST /api/jira/plan`: the dry-run plan for a backlog.
- `POST /api/jira/runs`: start a run for an approved backlog, returning the run result.
- `GET /api/jira/runs/{id}`: read a run.
- `POST /api/jira/runs/{id}/resume`: resume a run.

#### Scenario: Start run over HTTP
- **WHEN** a client posts the sample backlog to `/api/jira/runs` against a mocked Jira that accepts everything
- **THEN** the response is 200 with status `completed`, and every item has a key and URL

#### Scenario: Background start
- **WHEN** a client posts the sample backlog to `/api/jira/runs` with `background` set to true
- **THEN** the response is 202 with the run's ID, and polling `GET /api/jira/runs/{id}` eventually returns status `completed`

## ADDED Requirements

### Requirement: Background execution
Start and resume requests SHALL accept a `background` flag, which defaults to false. When it is true, the service SHALL record the run, answer 202 with the run's current view, and execute the run after responding. While the run executes, reads SHALL show each item's progress. Without the flag, behavior SHALL be unchanged.

#### Scenario: Progress visible while running
- **WHEN** a background run has created 4 of 16 items
- **THEN** reading the run returns status `running` with 4 items `created`

#### Scenario: Background resume of a busy run
- **WHEN** a background resume is requested while the run is executing
- **THEN** the request is rejected with 409

### Requirement: Run linked to its draft
A start request SHALL accept an optional draft ID. The run SHALL record it, and the run view SHALL include it. An unknown draft ID SHALL be rejected with 404 before anything is written to Jira.

#### Scenario: Unknown draft
- **WHEN** a run is started with draft ID `nope`
- **THEN** the response is 404 and no Jira request is made
