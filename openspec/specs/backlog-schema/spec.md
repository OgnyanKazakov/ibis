# backlog-schema Specification

## Purpose

Defines the shape and validation rules of a backlog (epics, tickets, sub-tasks and open questions) that the LLM proposes, the tech lead or architect edits, and the system later creates in Jira.

## Requirements

### Requirement: Three-level backlog structure
A backlog SHALL contain a project key, an ordered list of epics, and a list of open questions. Each epic SHALL contain an ordered list of tickets, and each ticket SHALL contain an ordered list of sub-tasks. Any of these lists MAY be empty.

#### Scenario: Valid three-level backlog is accepted
- **WHEN** a backlog with one epic, one ticket under it, and one sub-task under that ticket is validated
- **THEN** validation succeeds and the epic, ticket and sub-task are preserved in their given order

#### Scenario: Empty lists are allowed
- **WHEN** a backlog whose epic has no tickets and whose ticket has no sub-tasks is validated
- **THEN** validation succeeds

### Requirement: Epic fields
An epic SHALL have a `local_id`, a `summary` of at most 120 characters, a `goal`, and the lists `in_scope`, `out_of_scope` and `acceptance_criteria`.

#### Scenario: Epic summary too long
- **WHEN** an epic with a 121-character summary is validated
- **THEN** validation fails with an error that identifies the epic's summary field

#### Scenario: Epic missing goal
- **WHEN** an epic without a `goal` is validated
- **THEN** validation fails with an error that identifies the missing field

### Requirement: Ticket fields
A ticket SHALL have a `local_id`, a `type` of Story, Task, Spike or Bug, a `summary` of at most 120 characters, a `description`, at least one acceptance criterion, an `estimate_points` that is 1, 2, 3, 5, 8 or empty, a list of `labels`, and a `depends_on` list of local IDs.

#### Scenario: Unsupported ticket type
- **WHEN** a ticket with type "Initiative" is validated
- **THEN** validation fails with an error naming the allowed types

#### Scenario: Ticket without acceptance criteria
- **WHEN** a ticket with an empty acceptance criteria list is validated
- **THEN** validation fails with an error that identifies the acceptance criteria field

#### Scenario: Non-Fibonacci estimate
- **WHEN** a ticket with `estimate_points` of 4 is validated
- **THEN** validation fails

#### Scenario: Missing estimate is allowed
- **WHEN** a ticket with no estimate is validated
- **THEN** validation succeeds and the estimate is empty

### Requirement: Sub-task fields
A sub-task SHALL have a `local_id`, a `summary` of at most 120 characters, and a `description`. A sub-task SHALL NOT contain sub-tasks of its own.

#### Scenario: Valid sub-task
- **WHEN** a sub-task with local ID "E1-T1-S1", a summary and a description is validated
- **THEN** validation succeeds

#### Scenario: Nested sub-tasks are rejected
- **WHEN** a sub-task that itself contains sub-tasks is validated
- **THEN** validation fails

### Requirement: Unique local IDs
Every `local_id` across all epics, tickets and sub-tasks in a backlog SHALL be unique, because local IDs are used for dependencies and for mapping to created Jira keys.

#### Scenario: Duplicate local ID across epics
- **WHEN** a backlog has two tickets in different epics that both use local ID "E1-T1"
- **THEN** validation fails with an error that names the duplicated ID

### Requirement: Dependency references do not block validation
Unresolved or cyclic `depends_on` references SHALL NOT cause schema validation to fail. They are reported as review warnings in a later milestone.

#### Scenario: Reference to a missing ticket
- **WHEN** a ticket depends on local ID "E9-T9", which does not exist in the backlog
- **THEN** schema validation succeeds

### Requirement: Open questions are preserved
The backlog SHALL carry `open_questions` as a list of free-text strings, which MAY be empty, and SHALL preserve their order.

#### Scenario: Open questions round-trip
- **WHEN** a backlog with two open questions is validated and serialized back to JSON
- **THEN** the output contains both questions in their original order

### Requirement: Machine-readable JSON Schema
The system SHALL produce a JSON Schema for the backlog, and for each of its parts, that expresses the field types, enumerations and length limits above and includes a description of each field.

#### Scenario: Schema export includes constraints and descriptions
- **WHEN** the JSON Schema for a ticket is generated
- **THEN** it lists the allowed ticket types and estimate values, the 120-character summary limit, and a non-empty description for every field

#### Scenario: Sample backlog is valid
- **WHEN** the synthetic sample backlog fixture is validated
- **THEN** validation succeeds, and the result serializes back to JSON equal to the fixture
