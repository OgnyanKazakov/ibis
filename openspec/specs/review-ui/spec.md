# review-ui Specification

## Purpose

The browser interface a tech lead uses to turn a pasted PRD into a created Jira backlog: propose, review and edit epics, tickets and sub-tasks, check the dry-run, create, and follow the results.

## Requirements

### Requirement: Step flow
The UI SHALL guide the TL through these steps in order: Spec, Epics, Tickets, Dry-run, Results. It SHALL show which step is current. The TL SHALL be able to go back to any earlier step until a run has started.

#### Scenario: Going back to edit epics
- **WHEN** the TL is on the Tickets step and opens the Epics step
- **THEN** the epics are shown for editing, with the tickets already generated kept

### Requirement: Draft list
The start screen SHALL list saved drafts, most recently updated first, with title, step and last update. From there the TL SHALL be able to open a draft, start a new one, or delete one after confirming.

#### Scenario: Reopen a draft
- **WHEN** the TL opens a draft from the list
- **THEN** the UI shows the draft's saved step with its saved content

### Requirement: Spec step
The Spec step SHALL take the pasted PRD, a project key and optional extra instructions. When Jira is configured, the project SHALL be chosen from the Jira project list. Otherwise it SHALL be typed. Proposing epics SHALL be disabled while the spec text or project key is empty.

#### Scenario: Jira not configured
- **WHEN** the backend reports no Jira flavor
- **THEN** the project key is a text field and a notice says that Jira creation is not configured

### Requirement: Epic review
The Epics step SHALL show the proposed epics with every field editable: summary, goal, in scope, out of scope, and acceptance criteria. The TL SHALL be able to add, delete and reorder epics before generating tickets.

#### Scenario: Deleted epic gets no tickets
- **WHEN** the TL deletes one of 3 proposed epics and generates tickets
- **THEN** the ticket request contains only the 2 remaining epics

### Requirement: Ticket generation and regeneration
Generating tickets SHALL request tickets for every epic that has none. The TL SHALL be able to regenerate the tickets of chosen epics, after confirming that their current tickets will be replaced. An epic whose generation failed SHALL show its error and a retry action.

#### Scenario: Retry a failed epic
- **WHEN** ticket generation reports a failure for E2 and the TL retries it
- **THEN** only E2 is sent for regeneration and the other epics keep their tickets

### Requirement: Backlog tree editing
The Tickets step SHALL show the backlog as an Epic → Ticket → Sub-task tree. Every field of every level SHALL be editable. The TL SHALL be able to add, delete and reorder items at each level, and to move a ticket to another epic.

#### Scenario: Move a ticket between epics
- **WHEN** the TL moves ticket E1-T2 to epic E3
- **THEN** E3 lists the ticket last with its fields, sub-tasks and ID unchanged, and E1 no longer lists it

### Requirement: Identifiers and dependencies stay consistent
New items SHALL get an ID not used elsewhere in the backlog. Dependencies SHALL be chosen from the backlog's tickets, excluding the ticket itself. Deleting a ticket SHALL remove it from every other ticket's dependencies and tell the TL how many were removed.

#### Scenario: Delete a ticket others depend on
- **WHEN** the TL deletes E1-T1 while E1-T2 and E2-T1 depend on it
- **THEN** neither ticket lists E1-T1 any more and the UI says 2 dependencies were removed

### Requirement: Blocking field errors
The UI SHALL mark fields that would fail backlog validation, such as an empty summary, a summary over 120 characters, or a ticket with no acceptance criteria. While any such field exists, moving to Dry-run SHALL be disabled, and the UI SHALL list each problem with a way to jump to it.

#### Scenario: Empty summary blocks the dry-run
- **WHEN** a ticket's summary is cleared
- **THEN** the field is marked, Dry-run is disabled, and the problem list names that ticket

### Requirement: Open questions shown prominently
The open questions returned by the model SHALL be visible on the Epics, Tickets and Dry-run steps, with their count. They are display-only.

#### Scenario: Questions follow the TL
- **WHEN** the backlog has 3 open questions and the TL is on the Tickets step
- **THEN** the 3 questions are visible without leaving the step

### Requirement: Autosave and restore
Edits SHALL be saved to the draft automatically within 2 seconds of the last change, and the UI SHALL show whether the latest edit is saved. Reloading the page SHALL restore the draft, its step and its content.

#### Scenario: Reload keeps edits
- **WHEN** the TL renames a ticket, waits for "Saved", and reloads the page
- **THEN** the same draft opens on the same step with the renamed ticket

### Requirement: Save conflicts are surfaced
If an autosave is rejected because the draft changed elsewhere, the UI SHALL stop autosaving and tell the TL. It SHALL offer to load the newer version or overwrite it with the local version.

#### Scenario: Draft edited in another tab
- **WHEN** an autosave is rejected with a conflict
- **THEN** the UI shows the conflict with both choices, and no further saves are sent until the TL chooses

### Requirement: Dry-run step
The Dry-run step SHALL show the plan for the current backlog:
- counts of epics, tickets, sub-tasks and links
- the Jira issue types needed
- skipped dependencies with their reason
- each planned request, with its body viewable

Creating SHALL require an explicit confirmation that names the project and the number of issues.

#### Scenario: Confirm before creating
- **WHEN** the TL chooses Create on a plan with 11 issues for project EXP
- **THEN** a confirmation names EXP and 11 issues, and no run starts until it is accepted

### Requirement: Results and resume
After creating, the Results step SHALL show progress while the run executes. It SHALL then show the run status and each item with its state, Jira link or error. A partial run or a failed preflight SHALL offer Resume. Once a run starts, the draft's backlog SHALL be read-only, and the TL SHALL be able to copy it into a new draft.

#### Scenario: Partial run resumed
- **WHEN** a run ends `partial` and the TL chooses Resume
- **THEN** the run is resumed and the results update to the new status

#### Scenario: Reload during creation
- **WHEN** the page is reloaded while a run is executing
- **THEN** the Results step reopens and keeps showing that run's progress

### Requirement: Error display
Backend errors SHALL be shown in plain language, never as raw JSON alone:
- the context window being too small, with the estimate and the limit
- invalid model output, with its validation errors and the raw output available
- the model being unavailable
- Jira not configured, naming the missing settings
- Jira errors

#### Scenario: PRD too large
- **WHEN** proposing epics returns 413 with an estimate of 40000 tokens and a limit of 32768
- **THEN** the UI says the PRD is too large for the model's context and shows both numbers

### Requirement: Provenance shown
The Tickets step SHALL show which versions generated the backlog: the rules version, the epics and tickets prompt versions, and the model, taken from the draft's latest proposal records. If later records used different versions for some epics, it SHALL say so.

#### Scenario: Versions on the Tickets step
- **WHEN** a draft's epics were proposed with rules v4 and epics prompt v2, and its tickets with tickets prompt v5, on model "qwen"
- **THEN** the Tickets step reads "Generated with rules v4 · epics prompt v2 · tickets prompt v5 · model qwen"

#### Scenario: Mixed versions
- **WHEN** E2's tickets were regenerated after the tickets prompt changed from v5 to v6
- **THEN** the Tickets step says that the tickets prompt versions differ between epics (v5, v6)

### Requirement: Resume with the current mapping
When a stopped run's mapping version differs from the active Jira mapping version, the Results step SHALL offer, next to Resume, a "Resume with current mapping (vN)" action that resumes using the active mapping. The Results step SHALL show the mapping versions the run used.

#### Scenario: Mapping fixed after a failure
- **WHEN** a run is `partial` with mapping v1 and the active mapping is v3
- **THEN** the Results step shows "Resume" and "Resume with current mapping (v3)", and choosing the second resumes with v3

### Requirement: Warnings shown while reviewing
The Tickets step and the Dry-run step SHALL show the review warnings for the current backlog, using the active review checks. They SHALL be updated as the TL edits, and grouped apart from blocking problems. Each warning naming an item SHALL offer a way to jump to it. When there are none, the steps SHALL say so.

#### Scenario: Warning updates after an edit
- **WHEN** the TL renames E3-T1 to the same summary as E1-T2
- **THEN** a duplicate warning naming E1-T2 and E3-T1 appears, and it disappears once the summary is changed back

### Requirement: Create confirmation mentions warnings
When warnings are open, the create confirmation SHALL say how many there are, in addition to the project and issue count.

#### Scenario: Confirm with warnings
- **WHEN** the TL creates a backlog of 11 issues for EXP with 2 open warnings
- **THEN** the confirmation names EXP, 11 issues and 2 warnings

### Requirement: Recoverable screen errors
If drawing a screen fails, the UI SHALL show a message that something went wrong, the error text, and a button to reload, instead of a blank page. A failed API request with a request ID SHALL show that ID as a reference.

#### Scenario: Unexpected server error
- **WHEN** an API call answers 500 with `request_id` "r-42"
- **THEN** the error message includes "Reference: r-42"

### Requirement: Backend unreachable banner
When the health check cannot reach the backend, the header SHALL show a banner saying so, with a retry action.

#### Scenario: Backend down at load
- **WHEN** the UI loads and `/api/health` cannot be reached
- **THEN** a banner says the backend cannot be reached, and Retry calls the health check again
