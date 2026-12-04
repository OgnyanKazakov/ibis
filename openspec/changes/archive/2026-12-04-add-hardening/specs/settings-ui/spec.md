# Spec Delta

## MODIFIED Requirements

### Requirement: Settings page
The UI SHALL offer a Settings page, reachable from the header on every screen. It SHALL have one tab per document: Breakdown rules, Epics prompt, Tickets prompt, Jira mapping and Review checks. Each tab SHALL show the active version's number, author and time.

#### Scenario: Open Settings
- **WHEN** the TL clicks Settings in the header
- **THEN** the Settings page opens on the Breakdown rules tab, showing the active version number and its author

## ADDED Requirements

### Requirement: Review checks form
The Review checks tab SHALL edit the maximum tickets per epic and the near-duplicate similarity in labelled number inputs. It SHALL explain each one, and save, compare and restore like the other tabs.

#### Scenario: Lower the epic limit
- **WHEN** the TL sets the maximum tickets per epic to 8 and saves as "Dana"
- **THEN** a new version is active with 8, and the Tickets step warns about epics with more than 8 tickets
