# browser-e2e Specification

## Purpose

A browser end-to-end suite that drives the built UI served by the real backend process, with a scripted model and a fake Jira, to catch integration problems that per-layer tests miss.

## Requirements

### Requirement: Runs offline against fakes
The suite SHALL start the real backend serving the built UI, a scripted fake model and a fake Jira HTTP server, all on localhost, with a fresh temporary database per run. It SHALL NOT contact vLLM, Jira or any other external host.

#### Scenario: No external hosts
- **WHEN** the suite runs on a machine without network access to vLLM or Jira
- **THEN** every test can pass, and the browser only requests localhost URLs

### Requirement: Full flow covered
The suite SHALL drive this whole flow in a browser:
- paste a PRD, propose epics, delete an epic, generate tickets
- edit and move a ticket, and see it after a reload
- run the dry-run and create, with a run that stops part-way
- resume, and see the Jira links

Afterwards, the fake Jira SHALL hold exactly one issue per backlog item, with the right parents.

#### Scenario: Partial run resumed without duplicates
- **WHEN** the fake Jira rejects the 5th write once and the TL clicks Resume
- **THEN** the run completes, and the fake Jira holds each epic, ticket and sub-task exactly once

### Requirement: Settings, warnings and error states covered
The suite SHALL cover:
- saving a rules version and seeing it in the next proposal's provenance line
- a diff and a restore in Settings
- a duplicate and a cycle shown as review warnings
- a changed review checks limit
- the not-found page for an unknown draft
- the backend-unreachable banner

#### Scenario: Provenance after a Settings change
- **WHEN** the TL saves a new rules version and then proposes epics and tickets
- **THEN** the Tickets step names the new rules version

### Requirement: Separate from the unit tests
The e2e suite SHALL run with `npm run e2e`. It SHALL NOT be part of `npm test`, and it SHALL build the UI before running.

#### Scenario: Unit tests unchanged
- **WHEN** `npm test` runs
- **THEN** no Playwright test is collected
