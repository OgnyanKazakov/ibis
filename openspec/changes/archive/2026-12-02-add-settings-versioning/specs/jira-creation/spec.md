# Spec Delta

## MODIFIED Requirements

### Requirement: Issue type mapping
Epics, tickets and sub-tasks SHALL be created with the Jira issue type names that the active Jira mapping gives for their kind and ticket type.

#### Scenario: Spike mapped to Task
- **WHEN** a Spike ticket is created while the active mapping's Spike type is "Task"
- **THEN** the create request uses issue type "Task"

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

### Requirement: Preflight before any write
Before its first create, a run SHALL verify that the target project exists and offers every issue type the backlog needs, and, on Data Center, that the mapping's Epic Link field is set. If not, the run SHALL fail without creating anything. The message SHALL name the missing types or fields and the Settings field to change. A plan request on Data Center without an Epic Link field SHALL fail with the same message.

#### Scenario: Missing Spike type
- **WHEN** the project offers Epic, Story, Task and Sub-task but the backlog contains a Spike mapped to "Spike"
- **THEN** the run fails before any create, with a message naming "Spike" and "Settings → Jira mapping → Spike"

#### Scenario: Data Center without Epic Link field
- **WHEN** a run is started on Data Center while the mapping has no Epic Link field
- **THEN** it fails before any create, with a message naming "Settings → Jira mapping → Epic Link field"

## ADDED Requirements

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
