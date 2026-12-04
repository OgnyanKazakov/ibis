# review-warnings Specification

## Purpose

Deterministic, non-blocking checks that help the tech lead spot weak spots in a proposed backlog (oversized or empty epics, near-duplicates, broken or circular dependencies) before creating it in Jira.

## Requirements

### Requirement: Epic size warnings
An epic with more tickets than the active review checks' `max_tickets_per_epic` SHALL produce a warning naming the epic and both numbers. An epic with no tickets SHALL produce a warning once the backlog has tickets in any epic.

#### Scenario: Oversized epic
- **WHEN** `max_tickets_per_epic` is 12 and epic E2 has 14 tickets
- **THEN** a warning says E2 has 14 tickets, more than the limit of 12

#### Scenario: Empty epic
- **WHEN** E1 and E3 have tickets and E2 has none
- **THEN** a warning says E2 has no tickets

### Requirement: Duplicate and near-duplicate summaries
Summaries SHALL be compared after normalizing case, punctuation and whitespace: epics with epics, tickets with tickets across the whole backlog, and sub-tasks within the same ticket. Identical normalized summaries SHALL produce a "duplicate" warning. Summaries whose similarity is at least the review checks' `near_duplicate_similarity` SHALL produce a "near-duplicate" warning. Each warning SHALL name both items.

#### Scenario: Duplicate tickets in different epics
- **WHEN** E1-T2 is "Export receipts as CSV" and E3-T1 is "export receipts as CSV."
- **THEN** a duplicate warning names E1-T2 and E3-T1

#### Scenario: Near-duplicate tickets
- **WHEN** the threshold is 0.85, and E1-T1 is "Capture a receipt photo with the camera" while E2-T3 is "Capture receipt photos with the camera"
- **THEN** a near-duplicate warning names E1-T1 and E2-T3

#### Scenario: Different summaries
- **WHEN** two tickets are "Capture a receipt photo" and "Store receipts securely"
- **THEN** no warning is produced for that pair

### Requirement: Dependency warnings
A `depends_on` entry that names no ticket in the backlog SHALL produce a warning naming both IDs. Each dependency cycle SHALL produce one warning that lists the cycle in order, starting from its first ticket in backlog order.

#### Scenario: Missing dependency
- **WHEN** E1-T1 depends on E9-T9, which is not in the backlog
- **THEN** a warning says E1-T1 depends on E9-T9, which is not in the backlog

#### Scenario: Cycle
- **WHEN** E1-T1 depends on E1-T2, E1-T2 depends on E2-T1, and E2-T1 depends on E1-T1
- **THEN** one warning reads "Dependency cycle: E1-T1 → E1-T2 → E2-T1 → E1-T1"

### Requirement: Warnings never block
Warnings SHALL NOT disable any step or action. The blocking field errors (empty or overlong summaries, missing acceptance criteria) SHALL remain separate from warnings.

#### Scenario: Create with warnings
- **WHEN** a valid backlog has 2 warnings and the TL is on the Dry-run step
- **THEN** Create is enabled
