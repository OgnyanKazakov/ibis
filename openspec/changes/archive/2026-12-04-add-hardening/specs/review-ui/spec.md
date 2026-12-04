# Spec Delta

## ADDED Requirements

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
