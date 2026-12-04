# Spec Delta

## ADDED Requirements

### Requirement: Scripted fake model for a running service
When `LLM_PROVIDER=fake` and `LLM_FAKE_SCRIPT` names a JSON file, the service SHALL answer:
- epic proposals from the file's `epics` list, in order
- ticket proposals from the file's `tickets` lists, keyed by the target epic ID, in order

The answers SHALL pass through the same validation as real model output. When the matching list is used up, the request SHALL fail as "model unavailable". The file SHALL be read once at startup.

#### Scenario: Ticket answers by epic
- **WHEN** the script has ticket answers for E1 and E2, and tickets are requested for E2 then E1
- **THEN** E2 gets the E2 answer and E1 gets the E1 answer

#### Scenario: Script used up
- **WHEN** the script has one epics answer and epics are proposed twice
- **THEN** the second request answers 502 with error `model_unavailable`
