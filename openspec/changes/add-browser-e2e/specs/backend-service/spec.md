# Spec Delta

## ADDED Requirements

### Requirement: Fake model script setting
The service SHALL accept `LLM_FAKE_SCRIPT`, the path of a JSON file with `epics` and `tickets` answers. It is used only when `LLM_PROVIDER=fake`. A missing file or malformed JSON SHALL fail startup naming the setting.

#### Scenario: Malformed script
- **WHEN** the service starts with `LLM_PROVIDER=fake` and `LLM_FAKE_SCRIPT` pointing to a file that is not valid JSON
- **THEN** startup fails with a message naming `LLM_FAKE_SCRIPT`
