# Spec Delta

## ADDED Requirements

### Requirement: Logging and seed content settings
The service SHALL accept:
- `LOG_LEVEL`: default `INFO`.
- `LOG_FORMAT`: `text` or `json`, default `text`.
- `SEED_CONTENT_DIR`: the folder that holds `prompts/` and `rules/` for seeding. It defaults to the repository root when running from source.

Invalid values SHALL fail startup naming the setting.

#### Scenario: Invalid log format
- **WHEN** the service starts with `LOG_FORMAT=xml`
- **THEN** startup fails with a message naming `LOG_FORMAT` and the allowed values

#### Scenario: Seed folder in an image
- **WHEN** the service starts on an empty database with `SEED_CONTENT_DIR=/app`, and `/app/rules/breakdown.md` exists
- **THEN** the rules are seeded from `/app/rules/breakdown.md`
