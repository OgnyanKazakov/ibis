# draft-storage Specification

## Purpose

Keeps a tech lead's work in progress (the pasted PRD, the backlog being edited and the step reached) on the server, so it survives a page reload or a closed browser and can be resumed later.

## Requirements

### Requirement: Draft content
A draft SHALL hold a title, the spec text, the target project key, optional extra instructions, the current step (`spec`, `epics`, `tickets`, `plan` or `results`), the backlog being edited, and creation and update timestamps. The title SHALL default to the first heading or first line of the spec text, cut to 80 characters.

#### Scenario: Title from the spec
- **WHEN** a draft is created with spec text starting with `# Expense approvals`
- **THEN** its title is `Expense approvals`

### Requirement: Incomplete backlogs are saved
Saving a draft SHALL accept a backlog that does not yet pass backlog validation, such as an empty summary or a ticket with no acceptance criteria. It SHALL reject content that is not a JSON object with a 422, and a request larger than 2 MB with a 413.

#### Scenario: Saving a half-edited ticket
- **WHEN** a draft is saved with a ticket whose summary is empty
- **THEN** the save succeeds and a later read returns the empty summary unchanged

#### Scenario: Oversized draft
- **WHEN** a draft save carries 3 MB of spec text
- **THEN** the response is 413 and the stored draft is unchanged

### Requirement: Stale writes rejected
Each draft SHALL carry a revision number that increases by one on every save. A save SHALL state the revision it was based on. If that is not the current revision, the save SHALL be rejected with 409 and return the current draft.

#### Scenario: Two tabs edit the same draft
- **WHEN** tab A and tab B both load revision 3, tab A saves, and then tab B saves based on revision 3
- **THEN** tab A's save returns revision 4, and tab B's save is rejected with 409 and the revision 4 content

### Requirement: Drafts survive restarts
Drafts SHALL be stored in the same SQLite database as run records and SHALL be readable after the service restarts.

#### Scenario: Restart
- **WHEN** a draft is saved and the service is restarted
- **THEN** reading the draft returns the saved content and revision

### Requirement: Draft runs
A draft SHALL list the Jira runs started from it, newest first, each with its ID, status and creation time.

#### Scenario: Run started from a draft
- **WHEN** a run is started with a draft's ID
- **THEN** reading that draft lists the run with its current status

### Requirement: Draft HTTP API
The service SHALL expose these endpoints:
- `POST /api/drafts`: create a draft.
- `GET /api/drafts`: list drafts, most recently updated first, without spec text or backlog.
- `GET /api/drafts/{id}`: read one draft.
- `PUT /api/drafts/{id}`: save a draft.
- `DELETE /api/drafts/{id}`: delete a draft.

An unknown draft SHALL return 404. Deleting a draft SHALL NOT delete its run records.

#### Scenario: Create, list and read
- **WHEN** a client creates a draft and then lists drafts
- **THEN** the new draft appears first with its title and revision 1, and reading it returns its spec text

#### Scenario: Delete keeps runs
- **WHEN** a draft with one run is deleted
- **THEN** reading the draft returns 404 and reading the run still succeeds

### Requirement: Draft proposal history
Reading a draft SHALL include its proposal records, newest first, each with its pass, epic IDs, rules version, prompt version, model and time. Deleting a draft SHALL keep its proposal records.

#### Scenario: Ticket regeneration recorded
- **WHEN** a draft's epics were proposed once and the tickets of E2 were then regenerated
- **THEN** reading the draft lists two records, the newest being the `tickets` pass for epic E2
