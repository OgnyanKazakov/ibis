# Spec Delta

## RENAMED Requirements

- FROM: `### Requirement: Prompts are files, not code`
- TO: `### Requirement: Prompts and rules come from the active version`

## MODIFIED Requirements

### Requirement: Prompts and rules come from the active version
The system prompts for pass 1 and pass 2 and the breakdown rules SHALL be taken from the active versions of `prompt_epics`, `prompt_tickets` and `rules` each time a proposal runs. The files `prompts/epics.md`, `prompts/tickets.md` and `rules/breakdown.md` SHALL only seed version 1. Saving a new version SHALL change the next proposal without a code change or restart.

#### Scenario: Edited rule takes effect
- **WHEN** a rules version saying "Stories are at most 5 points" is saved and an epic proposal is run
- **THEN** the prompt sent to the model contains "Stories are at most 5 points"

#### Scenario: Missing prompt file
- **WHEN** the service starts on an empty database and `prompts/tickets.md` does not exist
- **THEN** startup fails with an error naming the missing file
