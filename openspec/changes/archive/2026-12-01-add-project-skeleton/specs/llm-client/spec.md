# Spec Delta

## Purpose

Defines how the system asks a language model for a structured, schema-validated response, and provides a fake provider so the whole system can run and be tested offline and deterministically.

## ADDED Requirements

### Requirement: Structured response contract
A structured LLM request SHALL take a list of chat messages and a target schema, and SHALL return either a value that validates against that schema or a validation error that includes the model's raw output and the validation messages. The model SHALL NOT be given any tools.

#### Scenario: Valid response is returned as typed data
- **WHEN** a structured request targets the backlog schema and the provider returns valid backlog JSON
- **THEN** the caller receives a validated backlog

#### Scenario: Invalid response is reported, not passed on
- **WHEN** the provider returns JSON in which a ticket's summary is longer than 120 characters
- **THEN** the caller receives a validation error that contains the raw output and identifies the failing field

#### Scenario: Non-JSON response
- **WHEN** the provider returns text that is not JSON
- **THEN** the caller receives a validation error that contains the raw output

### Requirement: Selectable provider
The active provider SHALL be chosen by the `LLM_PROVIDER` setting, without code changes.

#### Scenario: Fake provider selected
- **WHEN** the service runs with `LLM_PROVIDER=fake`
- **THEN** structured requests are served by the fake provider

### Requirement: Deterministic fake provider
The fake provider SHALL return pre-scripted responses in the order they were scripted, SHALL record every request it receives (messages and target schema), and SHALL make no network calls. When no scripted response remains, it SHALL fail with a clear error instead of producing output.

#### Scenario: Scripted responses in order
- **WHEN** the fake provider is scripted with an invalid response followed by a valid one and receives two requests
- **THEN** the first request yields a validation error and the second yields validated data

#### Scenario: Requests are recorded
- **WHEN** a test sends a structured request through the fake provider
- **THEN** the test can inspect the exact messages and the target schema that were sent

#### Scenario: Script exhausted
- **WHEN** the fake provider receives more requests than it has scripted responses
- **THEN** the extra request fails with an error stating that no scripted response remains

### Requirement: Tests run without network access
The automated test suite SHALL fail any test that attempts a real outbound network connection.

#### Scenario: Accidental real call
- **WHEN** a test attempts to open a connection to an external host
- **THEN** that test fails with an error identifying the blocked connection
