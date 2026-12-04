# config-versions Specification

## Purpose

Keeps the architect-editable configuration (breakdown rules, the two prompts and the Jira mapping) as versioned documents, so every change is attributed, comparable and reversible, and each proposal and run can say which versions it used.

## Requirements

### Requirement: Versioned documents
The service SHALL keep five documents: `rules` (text), `prompt_epics` (text), `prompt_tickets` (text), `jira_mapping` (structured) and `review_checks` (structured). Each SHALL have its own versions numbered from 1. Each version SHALL store its content, a non-empty author name, an optional note of at most 200 characters, and its creation time. The newest version of a document SHALL be the active one.

#### Scenario: Saving creates the next version
- **WHEN** `rules` is at version 3 and an architect saves new rules as "Dana"
- **THEN** version 4 exists with that content and author "Dana", and version 4 is active

### Requirement: Saved versions take effect immediately
A newly saved version SHALL be used by the next proposal or Jira run without a restart.

#### Scenario: New rules used by the next proposal
- **WHEN** rules are saved containing "Stories are at most 5 points" and an epic proposal runs
- **THEN** the system message sent to the model contains "Stories are at most 5 points"

### Requirement: Seeding version 1
When a document has no versions at startup, the service SHALL create version 1 with the author `seed`:
- `rules` from `rules/breakdown.md`
- the prompts from `prompts/epics.md` and `prompts/tickets.md`
- `jira_mapping` from the Jira mapping environment settings
- `review_checks` from the built-in defaults

A document that already has versions SHALL NOT be re-seeded.

#### Scenario: First start
- **WHEN** the service starts on an empty database with `JIRA_ISSUE_TYPE_SPIKE=Task`
- **THEN** all five documents are at version 1 by `seed`, and the mapping's Spike type is "Task"

#### Scenario: Files changed later
- **WHEN** `rules/breakdown.md` is edited after seeding and the service restarts
- **THEN** the active rules are unchanged

#### Scenario: Existing database gains review checks
- **WHEN** the service starts on a database that has the four earlier documents but no `review_checks`
- **THEN** `review_checks` version 1 is created with the defaults, and the other documents are unchanged

### Requirement: Jira mapping content
The Jira mapping SHALL hold:
- an issue type name for each of Epic, Story, Task, Spike, Bug and Sub-task, each non-empty
- `story_points_field`, `epic_link_field` and `epic_name_field`, each empty or of the form `customfield_<digits>`
- a non-empty `link_type`
- `default_labels`, a list of labels added to every created issue

Invalid content SHALL be rejected with 422 naming each bad field.

#### Scenario: Malformed field ID
- **WHEN** a mapping is saved with `story_points_field` "points"
- **THEN** the response is 422 and names `story_points_field`

### Requirement: Prompt validation on save
A prompt version SHALL be rejected with 422 if it uses an unknown placeholder or has an unmatched `{{` or `}}`. Both prompts SHALL contain `{{rules}}` and `{{schema}}`, and the tickets prompt SHALL also contain `{{epic}}`. Allowed placeholders are `rules`, `schema` and `extra_instructions`, plus `epic` and `other_epics` in the tickets prompt. Empty rules SHALL be rejected.

#### Scenario: Placeholder removed
- **WHEN** a tickets prompt without `{{epic}}` is saved
- **THEN** the response is 422 naming `epic`, and the active version is unchanged

#### Scenario: Unknown placeholder
- **WHEN** an epics prompt containing `{{audience}}` is saved
- **THEN** the response is 422 naming `audience`

### Requirement: Stale saves rejected
A save SHALL state the version it was based on. If that is not the active version, the save SHALL be rejected with 409 and return the active version.

#### Scenario: Two architects edit the rules
- **WHEN** two architects both open rules version 2, one saves version 3, and the other then saves based on version 2
- **THEN** the second save is rejected with 409 and receives version 3

### Requirement: Restore an old version
Restoring version N SHALL create a new active version with N's content and the note "Restored version N", by the given author. Existing versions SHALL never be changed or deleted.

#### Scenario: Roll back the tickets prompt
- **WHEN** the tickets prompt is at version 5 and version 3 is restored by "Lee"
- **THEN** version 6 has version 3's content, author "Lee" and note "Restored version 3", and versions 1–5 are unchanged

### Requirement: History and diff
For each document, the service SHALL list its versions newest first (version, author, note, time), return any version's content, and return a line diff between any two versions. The mapping SHALL be compared as formatted JSON, one field per line.

#### Scenario: Diff two rules versions
- **WHEN** the diff between rules versions 1 and 2 is requested, where version 2 adds one line
- **THEN** the result marks exactly that line as added

### Requirement: Settings read API
The service SHALL expose these read endpoints, returning 404 for an unknown document or version:
- `GET /api/settings`: every document with its active version's number, author and time.
- `GET /api/settings/{document}`: the active version.
- `GET /api/settings/{document}/versions`: the history.
- `GET /api/settings/{document}/versions/{n}`: one version.
- `GET /api/settings/{document}/diff?from=a&to=b`: a diff.

#### Scenario: Unknown document
- **WHEN** a client reads `/api/settings/model`
- **THEN** the response is 404

### Requirement: Settings write API
The service SHALL expose `PUT /api/settings/{document}` to save a version, which answers 201, and `POST /api/settings/{document}/versions/{n}/restore` to restore one. Both take the author, an optional note and the version the change is based on.

#### Scenario: Save and read back
- **WHEN** a client saves rules based on the active version with author "Dana" and then reads `/api/settings/rules`
- **THEN** the save answers 201 and the read returns the new content with author "Dana"

### Requirement: Review checks content
The review checks SHALL hold `max_tickets_per_epic`, an integer from 1 to 100 (default 12), and `near_duplicate_similarity`, a number from 0.5 to 1.0 (default 0.85). Values outside those ranges SHALL be rejected with 422 naming the field.

#### Scenario: Out of range
- **WHEN** review checks are saved with `near_duplicate_similarity` 0.2
- **THEN** the response is 422 and names `near_duplicate_similarity`
