# Spec Delta

## ADDED Requirements

### Requirement: Jira mapping variables only seed
`JIRA_ISSUE_TYPE_*`, `JIRA_STORY_POINTS_FIELD`, `JIRA_EPIC_LINK_FIELD`, `JIRA_EPIC_NAME_FIELD` and `JIRA_LINK_TYPE` SHALL be used only to seed version 1 of the Jira mapping. Afterwards the active mapping SHALL win. At startup, the service SHALL log a warning naming each of these variables whose value differs from the active mapping, without printing any secret.

#### Scenario: Variable changed after seeding
- **WHEN** the mapping was seeded with Spike "Spike", and the service restarts with `JIRA_ISSUE_TYPE_SPIKE=Task`
- **THEN** the active Spike type is still "Spike", and the startup log warns that `JIRA_ISSUE_TYPE_SPIKE` differs from the active mapping and should be changed in Settings
