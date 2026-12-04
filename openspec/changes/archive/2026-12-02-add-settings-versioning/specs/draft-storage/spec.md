# Spec Delta

## ADDED Requirements

### Requirement: Draft proposal history
Reading a draft SHALL include its proposal records, newest first, each with its pass, epic IDs, rules version, prompt version, model and time. Deleting a draft SHALL keep its proposal records.

#### Scenario: Ticket regeneration recorded
- **WHEN** a draft's epics were proposed once and the tickets of E2 were then regenerated
- **THEN** reading the draft lists two records, the newest being the `tickets` pass for epic E2
