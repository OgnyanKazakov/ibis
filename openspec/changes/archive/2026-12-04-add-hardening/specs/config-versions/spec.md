# Spec Delta

## MODIFIED Requirements

### Requirement: Versioned documents
The service SHALL keep five documents: `rules` (text), `prompt_epics` (text), `prompt_tickets` (text), `jira_mapping` (structured) and `review_checks` (structured). Each SHALL have its own versions numbered from 1. Each version SHALL store its content, a non-empty author name, an optional note of at most 200 characters, and its creation time. The newest version of a document SHALL be the active one.

#### Scenario: Saving creates the next version
- **WHEN** `rules` is at version 3 and an architect saves new rules as "Dana"
- **THEN** version 4 exists with that content and author "Dana", and version 4 is active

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

## ADDED Requirements

### Requirement: Review checks content
The review checks SHALL hold `max_tickets_per_epic`, an integer from 1 to 100 (default 12), and `near_duplicate_similarity`, a number from 0.5 to 1.0 (default 0.85). Values outside those ranges SHALL be rejected with 422 naming the field.

#### Scenario: Out of range
- **WHEN** review checks are saved with `near_duplicate_similarity` 0.2
- **THEN** the response is 422 and names `near_duplicate_similarity`
