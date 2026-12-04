# settings-ui Specification

## Purpose

The browser page where tech leads and architects edit the breakdown rules, prompts and Jira mapping, see who changed what, compare versions, and roll back.

## Requirements

### Requirement: Settings page
The UI SHALL offer a Settings page, reachable from the header on every screen. It SHALL have one tab per document: Breakdown rules, Epics prompt, Tickets prompt, Jira mapping and Review checks. Each tab SHALL show the active version's number, author and time.

#### Scenario: Open Settings
- **WHEN** the TL clicks Settings in the header
- **THEN** the Settings page opens on the Breakdown rules tab, showing the active version number and its author

### Requirement: Editing and saving
Text documents SHALL be edited in a monospace text area. The Jira mapping SHALL be edited in a form with one labelled input per field, and default labels separated by commas. Save SHALL require an author name and accept an optional note. The author name SHALL be remembered in the browser for the next save. Save SHALL stay disabled while nothing changed or the author is empty.

#### Scenario: Author remembered
- **WHEN** the TL saves once as "Dana" and later opens another tab of Settings
- **THEN** the author field already reads "Dana"

### Requirement: Validation and conflicts shown
A save rejected for invalid content SHALL show each problem the backend named, and the edits SHALL be kept. A save rejected as stale SHALL say that someone else saved a newer version, and offer to load it, discarding the local edits.

#### Scenario: Invalid prompt
- **WHEN** the TL saves a tickets prompt without `{{epic}}`
- **THEN** the page shows that `epic` is required, and the text area still holds the edited prompt

### Requirement: Placeholder help
The prompt tabs SHALL list the placeholders that prompt may use, and mark which are required.

#### Scenario: Tickets prompt help
- **WHEN** the Tickets prompt tab is open
- **THEN** it lists `rules`, `schema`, `extra_instructions`, `epic` and `other_epics`, with `rules`, `schema` and `epic` marked required

### Requirement: History, diff and restore
Each tab SHALL list the document's versions newest first, with author, time and note. For any version the TL SHALL be able to view its content, view a diff against the previous version or the active one with added and removed lines marked, and restore it after confirming. A restore SHALL make that content active as a new version.

#### Scenario: Restore an older prompt
- **WHEN** the TL restores version 3 of the epics prompt and confirms
- **THEN** a new version appears at the top of the history with the note "Restored version 3", and the editor shows version 3's content

#### Scenario: Diff against previous
- **WHEN** the TL opens the diff of rules version 2 against version 1
- **THEN** added lines and removed lines are each marked distinctly

### Requirement: Review checks form
The Review checks tab SHALL edit the maximum tickets per epic and the near-duplicate similarity in labelled number inputs. It SHALL explain each one, and save, compare and restore like the other tabs.

#### Scenario: Lower the epic limit
- **WHEN** the TL sets the maximum tickets per epic to 8 and saves as "Dana"
- **THEN** a new version is active with 8, and the Tickets step warns about epics with more than 8 tickets
