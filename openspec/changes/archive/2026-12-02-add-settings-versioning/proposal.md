# Proposal

## Why

The architects need to tune how the model splits a PRD and how the backlog maps onto Jira without editing repo files, restarting the service or changing `.env`. INTERVIEW_DECISIONS.md asks for three things:
- A Settings area, open to everyone on the VPN, for the breakdown rules, both prompts and the Jira mapping.
- Every save becomes a version, with an author, a time, a diff and one-click rollback.
- Each run records the versions it used, which the milestone 6 eval needs.

Today prompts and rules are read from `prompts/` and `rules/`, the mapping comes from `JIRA_*` variables, and nothing records what produced a backlog. This change is milestone 4b.

## What Changes

- **Versioned settings documents (backend):** four documents, each versioned on its own and stored in the existing SQLite file:
  - **Breakdown rules:** text.
  - **Epics prompt:** text.
  - **Tickets prompt:** text.
  - **Jira mapping:** the issue type names for Epic, Story, Task, Spike, Bug and Sub-task; the story points, Epic Link and Epic Name field IDs; the link type; and new default labels added to every created issue.
- **Using the versions:** the newest version of each document is the one in use, so a save takes effect on the next proposal or run. Rolling back creates a new version with an old version's content, so history is never rewritten.
- **Validated saves:**
  - A prompt with an unknown placeholder, or missing a required one, is rejected.
  - A malformed field ID is rejected.
  - A save based on an outdated version is rejected (409), as with drafts.
  - Every save needs a free-text author name and can carry a short note.
- **Seeding:** on first start, version 1 of each document is created from `rules/breakdown.md`, `prompts/*.md` and the `JIRA_ISSUE_TYPE_*`, `JIRA_*_FIELD` and `JIRA_LINK_TYPE` values. **BREAKING:** after that, editing those files or variables no longer changes behaviour. The service logs a warning at startup when a mapping variable differs from the active mapping.
- **Provenance:**
  - Every proposal call records the rules and prompt versions and the model it used, linked to the draft when one is given, and returns them in its response.
  - Every Jira run records the mapping version and a snapshot of it. Resume uses that snapshot once anything has been created, so a mapping edit cannot change a half-finished run. A run that created nothing (for example a failed preflight) picks up the current mapping, so "fix the mapping, then resume" still works.
- **Messages point at Settings:** preflight and plan errors now say which Settings field to change, for example "Settings → Jira mapping → Spike", instead of naming environment variables.
- **Settings UI (frontend):** a `/settings` page linked from the header, with a tab per document:
  - an editor, with a form for the Jira mapping
  - the author name, remembered in the browser
  - a history list with View, a diff against the previous or current version, and Restore
  - placeholder help for the prompts
- **Review UI:** the Tickets step shows which rules, prompt and model versions generated the backlog.
- **CLI:** the propose CLI uses the active stored versions, the same as the service.

## Capabilities

### New Capabilities
- `config-versions`: the versioned settings documents: seeding, validation, history, diff, restore, the active version, and the HTTP API.
- `settings-ui`: the browser page where architects edit, compare and restore those documents.

### Modified Capabilities
- `prompt-templates`: prompts and rules come from the active stored version instead of files, and the files only seed version 1.
- `jira-creation`: issue types, fields and the link type come from the active Jira mapping; default labels are added; preflight names Settings fields; runs record and pin their mapping version.
- `backend-service`: the Jira mapping variables only seed version 1, with a warning on startup when they differ.
- `backlog-proposal`: proposal calls record and return the versions and model they used.
- `draft-storage`: a draft lists its proposal records.
- `review-ui`: a Settings link in the header, and the versions that generated the backlog are shown.

## Impact

- **Backend:**
  - new `config/` package: the `JiraMapping` model, the store and the seeding
  - new `api/settings.py`
  - a `StoredTemplateSource` that replaces `FileTemplateSource` in the app and the CLI
  - `jira/plan.py`, `jira/flavors.py` and `jira/runner.py` take a `JiraMapping` instead of reading `Settings`
  - `storage/db.py` gains tables `config_versions` and `proposal_events`, and `runs` gains `mapping_version` and `mapping_json`
  - no new Python dependencies: diffs use the standard library's `difflib`
- **Frontend:** new `SettingsPage` and its tests, a header link, and a provenance line on the Tickets step. No new npm packages.
- **Docs:**
  - README: the Settings section, and the seed-only note for the mapping variables in "Configuration" and "Still to confirm"
  - `.env.example`: comments
  - the target-environment runbook: checks J2, J3, J7, J8, U3 and U4 now change the mapping through Settings or its API, not `.env`. A new check U5 covers the Settings page.
- **Data:** existing databases gain the new tables and columns in place. Runs from before this change have no mapping snapshot; on resume they use the current mapping, as they do today.
- **Out of scope:**
  - model parameters, which stay in `.env` by decision
  - Jira credentials and base URL
  - access control (open to all on the VPN)
  - editing sample PRDs or eval data (milestone 6)
