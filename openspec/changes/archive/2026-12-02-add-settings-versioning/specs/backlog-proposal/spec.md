# Spec Delta

## MODIFIED Requirements

### Requirement: Proposal HTTP API
The service SHALL expose `POST /api/propose/epics` and `POST /api/propose/tickets` for the two passes. Apart from the provenance record, neither endpoint stores anything. Input validation errors SHALL return 422. Context-window rejections SHALL return 413. A pass 1 model failure SHALL return 502 with the validation errors or the transport error. A pass 2 response with failed epics SHALL still return 200, with the failures listed.

#### Scenario: Pass 1 over HTTP with the fake provider
- **WHEN** a client posts the sample PRD to `/api/propose/epics` with the fake provider scripted with valid epics
- **THEN** the response is 200 and contains the epics and open questions

#### Scenario: Pass 1 model failure over HTTP
- **WHEN** the scripted model output is invalid twice
- **THEN** the response is 502 and includes the validation messages

## ADDED Requirements

### Requirement: Proposal provenance
Every proposal call that returns a proposal (including a pass-2 result with failed epics) SHALL record:
- the pass (`epics` or `tickets`)
- the epic IDs requested, for pass 2
- the versions of `rules` and of the pass's prompt
- the model name
- the time
- the draft ID, when the request gives one

The response SHALL include the versions and model it used. A request rejected with an error records nothing. An unknown draft ID SHALL be rejected with 404 before any model call.

#### Scenario: Versions returned and recorded
- **WHEN** epics are proposed for draft D while rules are at version 4 and the epics prompt at version 2
- **THEN** the response reports rules version 4 and prompt version 2, and draft D lists a proposal record with those versions
