# prompt-templates Specification

## Purpose

Defines the prompt templates and breakdown-rule files that steer the model's proposals, what they must contain, and how they are filled in for each pass.

## Requirements

### Requirement: Prompts and rules come from the active version
The system prompts for pass 1 and pass 2 and the breakdown rules SHALL be taken from the active versions of `prompt_epics`, `prompt_tickets` and `rules` each time a proposal runs. The files `prompts/epics.md`, `prompts/tickets.md` and `rules/breakdown.md` SHALL only seed version 1. Saving a new version SHALL change the next proposal without a code change or restart.

#### Scenario: Edited rule takes effect
- **WHEN** a rules version saying "Stories are at most 5 points" is saved and an epic proposal is run
- **THEN** the prompt sent to the model contains "Stories are at most 5 points"

#### Scenario: Missing prompt file
- **WHEN** the service starts on an empty database and `prompts/tickets.md` does not exist
- **THEN** startup fails with an error naming the missing file

### Requirement: Template placeholders
Templates SHALL support the placeholders `{{rules}}`, `{{schema}}`, `{{extra_instructions}}` and, for pass 2, `{{epic}}` and `{{other_epics}}`. Every placeholder SHALL be filled before sending, and an unknown placeholder SHALL be an error. The spec text SHALL be sent as a separate user message, never pasted into the template.

#### Scenario: All placeholders filled
- **WHEN** a ticket proposal prompt is built
- **THEN** the system message contains no `{{` sequences, and the spec text is in the user message

#### Scenario: Unknown placeholder
- **WHEN** a template contains `{{audience}}`
- **THEN** building the prompt fails with an error naming `audience`

#### Scenario: Spec text containing braces
- **WHEN** the spec text contains "{{rules}}"
- **THEN** it is sent unchanged in the user message and is not treated as a placeholder

### Requirement: Field-level schema in the prompt
The `{{schema}}` placeholder SHALL render the target response's JSON Schema, including each field's description, even though output is also constrained by structured decoding.

#### Scenario: Schema rendered for pass 2
- **WHEN** a ticket proposal prompt is built
- **THEN** the system message contains the description of the `acceptance_criteria` field

### Requirement: Required prompt guidance
The shipped prompts SHALL instruct the model to output only JSON matching the schema, to never invent requirements and to list gaps as open questions instead, and to follow the breakdown rules. The shipped prompts SHALL carry an attribution to Atlassian's Apache-2.0 spec-to-backlog skill.

#### Scenario: Guidance present in shipped prompts
- **WHEN** the shipped `prompts/epics.md` and `prompts/tickets.md` are read
- **THEN** each contains the open-questions instruction, the JSON-only instruction, the `{{rules}}` placeholder, and the Atlassian attribution

### Requirement: Seed breakdown rules
`rules/breakdown.md` SHALL ship with the team conventions: an epic is a deliverable user-facing outcome of about 1–3 sprints; a story is a vertical slice that one developer completes in at most one sprint (at most 8 points), split if bigger; technical work is a Task; unknowns are a Spike; every ticket has testable acceptance criteria; sub-tasks are concrete steps of their ticket.

#### Scenario: Seed rules shipped
- **WHEN** the shipped `rules/breakdown.md` is read
- **THEN** it states the 8-point story limit and the Task, Spike and sub-task conventions
