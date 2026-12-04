# jira-creation Specification

## Purpose

Turns a TL-approved backlog into Jira epics, tickets, sub-tasks and dependency links. Creation is deterministic and can be previewed as a dry-run. It records every created key, so a run that fails halfway can be resumed without creating duplicates.

## Requirements

### Requirement: Create order
A run SHALL create all epics first, then every ticket parented to its epic, then every sub-task parented to its ticket, then one link per resolvable `depends_on` entry. Within each group it follows backlog order. Issues SHALL be created one at a time.

#### Scenario: Order of calls
- **WHEN** a backlog with 2 epics, 3 tickets, 1 sub-task and 1 dependency is created
- **THEN** Jira receives 2 epic creates, then 3 ticket creates, then 1 sub-task create, then 1 link create, in that order

### Requirement: Issue type mapping
Epics, tickets and sub-tasks SHALL be created with the Jira issue type names that the active Jira mapping gives for their kind and ticket type.

#### Scenario: Spike mapped to Task
- **WHEN** a Spike ticket is created while the active mapping's Spike type is "Task"
- **THEN** the create request uses issue type "Task"

### Requirement: Parent linkage per flavor
Sub-tasks SHALL be parented with the `parent` field on both flavors. Tickets SHALL be attached to their epic with the `parent` field on Cloud, and with the `JIRA_EPIC_LINK_FIELD` field on Data Center. On Data Center, epics SHALL also set `JIRA_EPIC_NAME_FIELD` to the epic summary.

#### Scenario: Cloud ticket parent
- **WHEN** a ticket of epic EXP-1 is created on Cloud
- **THEN** its request contains `"parent": {"key": "EXP-1"}`

#### Scenario: Data Center ticket epic link
- **WHEN** a ticket of epic EXP-1 is created on Data Center with `JIRA_EPIC_LINK_FIELD=customfield_10014`
- **THEN** its request contains `"customfield_10014": "EXP-1"` and no `parent` field

#### Scenario: Data Center epic name
- **WHEN** an epic is created on Data Center with `JIRA_EPIC_NAME_FIELD=customfield_10011`
- **THEN** its request sets `customfield_10011` to the epic summary

### Requirement: Field content
Each issue SHALL carry its summary and a description rendered from its content:
- epics: goal, in scope, out of scope and acceptance criteria
- tickets: description and acceptance criteria
- sub-tasks: description

Labels SHALL be the item's own labels, the mapping's default labels and the run label, without duplicates and with whitespace replaced by hyphens. A ticket's estimate SHALL be written to the mapping's story points field only when that field is set and the estimate is present.

#### Scenario: Acceptance criteria in description
- **WHEN** a ticket with two acceptance criteria is created
- **THEN** its description contains both criteria as a list under an "Acceptance criteria" heading

#### Scenario: Story points only when configured
- **WHEN** a ticket with estimate 5 is created while the mapping has no story points field
- **THEN** its request contains no story points field

#### Scenario: Label sanitized
- **WHEN** a ticket has the label "mobile app"
- **THEN** its request contains the label "mobile-app"

#### Scenario: Default labels
- **WHEN** the mapping's default labels are "spec2backlog" and a ticket has the label "mobile"
- **THEN** its request carries the labels "mobile", "spec2backlog" and the run label

### Requirement: Dependency links
For each ticket that depends on another ticket in the backlog, the system SHALL create one link of type `JIRA_LINK_TYPE` in which the dependency blocks the dependent ticket. A `depends_on` entry that matches no ticket in the backlog SHALL be skipped and reported, never sent to Jira.

#### Scenario: Blocks link
- **WHEN** ticket E1-T2 (EXP-4) depends on E1-T1 (EXP-3)
- **THEN** a link is created stating that EXP-3 blocks EXP-4

#### Scenario: Missing dependency skipped
- **WHEN** a ticket depends on "E9-T9", which is not in the backlog
- **THEN** no link is created for it, and the run reports it as a skipped link

### Requirement: Dry-run plan
The system SHALL produce, without contacting Jira, the ordered list of API calls a run would make. Each call has a method, path and request body. Keys not known yet SHALL appear as placeholders naming the local ID (e.g. `{E1}`). Skipped links SHALL be listed as well.

#### Scenario: Plan without network
- **WHEN** a plan is requested for the sample backlog
- **THEN** it lists one create call per epic, ticket and sub-task and one link call per resolvable dependency, in creation order, with placeholders for parent keys, and no HTTP request is made

#### Scenario: Plan matches execution
- **WHEN** a run is executed for the same backlog against a mocked Jira
- **THEN** the requests Jira receives match the plan's calls in order, with placeholders replaced by the created keys and the run label filled in

### Requirement: Preflight before any write
Before its first create, a run SHALL verify that the target project exists and offers every issue type the backlog needs, and, on Data Center, that the mapping's Epic Link field is set. If not, the run SHALL fail without creating anything. The message SHALL name the missing types or fields and the Settings field to change. A plan request on Data Center without an Epic Link field SHALL fail with the same message.

#### Scenario: Missing Spike type
- **WHEN** the project offers Epic, Story, Task and Sub-task but the backlog contains a Spike mapped to "Spike"
- **THEN** the run fails before any create, with a message naming "Spike" and "Settings → Jira mapping → Spike"

#### Scenario: Data Center without Epic Link field
- **WHEN** a run is started on Data Center while the mapping has no Epic Link field
- **THEN** it fails before any create, with a message naming "Settings → Jira mapping → Epic Link field"

### Requirement: Run records
Starting a run SHALL store a snapshot of the approved backlog, the project, a unique run label `s2b-<8 hex chars>`, and the state of every planned item. Each Jira key SHALL be stored as soon as the item is created. Run records SHALL survive a service restart.

#### Scenario: Keys recorded as they are created
- **WHEN** a run fails while creating its third issue
- **THEN** the stored run lists the first two items with their Jira keys and the third as failed

#### Scenario: Run survives restart
- **WHEN** the service restarts after a partially failed run
- **THEN** the run and its recorded keys can still be read and resumed

### Requirement: Stop on first failure
A run SHALL stop at the first item that fails. The result SHALL list every created item with its Jira key and browse URL, the failed item with its error, and the items not attempted.

#### Scenario: Failure mid-run
- **WHEN** creating the second of three tickets fails with a Jira field error
- **THEN** no further items are attempted, and the result shows the epics and first ticket as created with links, the second ticket as failed with the field error, and the rest as not attempted

### Requirement: Resume without duplicates
Resuming a run SHALL use its stored snapshot and skip every item that already has a Jira key. If an item was in progress when the run stopped and its outcome is unknown, the system SHALL search the project for issues carrying the run label. An issue found there that is not yet recorded SHALL be adopted as that item's key instead of creating a new one. For an in-progress link, the system SHALL check the dependent issue's existing links before creating it.

#### Scenario: Resume after failure
- **WHEN** a run that failed on its second ticket is resumed and Jira now accepts the request
- **THEN** the epics and the first ticket are not created again, and creation continues from the second ticket

#### Scenario: Lost response adopted
- **WHEN** Jira created a ticket but the response was lost, and the run is resumed
- **THEN** the label search finds the unrecorded issue, its key is adopted, and no second issue is created for that ticket

#### Scenario: Resume of a completed run
- **WHEN** a completed run is resumed
- **THEN** no requests are sent to Jira, and the result is unchanged

### Requirement: One execution per run at a time
A run SHALL NOT be executed by two requests at once. A second start or resume while the run is executing SHALL be rejected. A run that was executing when the service stopped SHALL be resumable after restart.

#### Scenario: Concurrent resume rejected
- **WHEN** a resume is requested while the same run is executing
- **THEN** the request is rejected with a conflict error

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

### Requirement: Jira API status codes
A failed or partial run SHALL still return 200 with its status. Missing Jira configuration SHALL return 503 naming the missing settings. An unknown run SHALL return 404. A concurrent execution SHALL return 409.

#### Scenario: Jira not configured
- **WHEN** `/api/jira/projects` is called with no Jira settings
- **THEN** the response is 503 and names the missing settings

#### Scenario: Partial run over HTTP
- **WHEN** a run fails halfway against a mocked Jira
- **THEN** the response is 200 with status `partial`

#### Scenario: Unknown run
- **WHEN** `/api/jira/runs/nope/resume` is called
- **THEN** the response is 404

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

### Requirement: Run pins its Jira mapping
Starting a run SHALL record the active mapping's version and a snapshot of it. A resumed run that has created at least one item SHALL use its snapshot by default. A resume that asks to use the current mapping, or that resumes a run which has created nothing, SHALL take the active mapping as the run's new snapshot. The run view SHALL list every mapping version the run used, in order, plus the active version. The dry-run plan SHALL report its mapping version.

#### Scenario: Mapping edited mid-run
- **WHEN** a run created 3 issues and stopped, the Spike type is then changed in Settings, and the run is resumed
- **THEN** the remaining items are created with the run's original mapping

#### Scenario: Resume with the current mapping
- **WHEN** a run stopped because Jira rejected the story points field, the field is corrected in Settings as version 3, and the run is resumed with the current mapping
- **THEN** the remaining items use version 3, and the run lists mapping versions 1 and 3

#### Scenario: Fix the mapping after a failed preflight
- **WHEN** a run failed preflight because "Spike" is missing, the Spike type is set to "Task", and the run is resumed
- **THEN** the run uses the new mapping, records its version, and completes
