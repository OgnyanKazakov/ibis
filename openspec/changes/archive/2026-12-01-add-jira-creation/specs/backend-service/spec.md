# Spec Delta

## ADDED Requirements

### Requirement: Jira creation settings
The service SHALL accept:
- `JIRA_EPIC_NAME_FIELD`: the Data Center "Epic Name" custom field ID. Optional; it is a to-confirm value.
- `JIRA_LINK_TYPE`: the issue link type used for dependencies. Default `Blocks`.
- `DATABASE_PATH`: the SQLite file for run records. Default `data/spec2backlog.db`, relative to the working directory. Its parent directory is created when needed.

#### Scenario: Defaults
- **WHEN** the service starts without these variables
- **THEN** the link type is `Blocks`, the database path is `data/spec2backlog.db`, and no Epic Name field is set

#### Scenario: Database directory created
- **WHEN** the service starts with `DATABASE_PATH` pointing into a directory that does not exist
- **THEN** the directory is created and run records are stored there
