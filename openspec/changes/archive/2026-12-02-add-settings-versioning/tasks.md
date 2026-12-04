# Tasks

## 1. Versioned config store

- [x] 1.1 Add the `config_versions` table to `storage/db.py` and implement `ConfigStore`: active version, save with a `base_version` check (409 on a stale save, including a concurrent double insert), history newest first, get a version, restore (new version, note "Restored version N"), and a 200 KB limit. Verify with tests on a temp DB: version numbering, the two-architects conflict, restore leaving old versions untouched, and reopening the file
- [x] 1.2 Implement the `JiraMapping` model and validation for each document: prompts (allowed and required placeholders, unmatched braces, via `render()`), non-empty rules, mapping field IDs and non-empty names. Verify with unit tests: `{{audience}}` rejected, tickets prompt without `{{epic}}` rejected, `story_points_field: "points"` rejected with the field named, and the shipped prompts and rules accepted
- [x] 1.3 Implement the line diff (`difflib`, mapping as formatted JSON) and verify with tests: one added line, a replaced line shown as remove plus add, and a mapping field change shown on its own line
- [x] 1.4 Implement seeding from `rules/breakdown.md`, `prompts/*.md` and the Jira mapping settings (author `seed`, no re-seed), plus the startup drift warning. Verify with tests: first start creates four version-1 documents, an edited file after seeding changes nothing, a missing seed file fails startup naming it, and a changed `JIRA_ISSUE_TYPE_SPIKE` logs one warning naming the variable with no secret values in the log

## 2. Settings API

- [x] 2.1 Add `/api/settings` (list, active, versions, one version, diff, save, restore) with 404, 409, 413 and 422 (`invalid_settings` with problems), seed in `create_app`, and wire everything in. Verify with TestClient tests: save then read back (201), unknown document 404, stale save 409 with the current version, invalid prompt 422 leaving the active version unchanged, restore, and a diff over HTTP
- [x] 2.2 Document Settings in the README (endpoints, versioning and restore, the seed-only mapping variables and the startup warning) and mark the mapping variables as seed-only in `.env.example`. Verify the documented request shapes match the tests

## 3. Prompts from stored versions and provenance

- [x] 3.1 Add `TemplateSource.snapshot()`, `StoredTemplateSource`, and one snapshot per proposal call in `ProposalService`. Switch the app and the CLI to the stored source (the CLI seeds first and prints the versions to stderr). Verify with tests: a rules version saved over HTTP appears in the next system message, all pass-2 calls in one request use the same versions even if a save happens mid-request, and the CLI uses stored versions
- [x] 3.2 Add the `proposal_events` table, the optional `draft_id` on both proposal requests (unknown draft → 404 before any model call), `versions` and `model` in the responses, and `proposals` on `GET /api/drafts/{id}` (kept after the draft is deleted). Verify with tests: the versions are returned and recorded, a regenerated epic adds a `tickets` record for that epic, 413/422/404 record nothing, and a deleted draft keeps its records

## 4. Jira mapping in plans and runs

- [x] 4.1 Make `build_plan`, the flavors and `JiraRunService` take a `JiraMapping` from the active version. Add the default labels (de-duplicated, sanitized), name Settings fields in preflight and Epic Link messages, and add `mapping_version` to `Plan`. Update the existing Jira tests to build mappings and keep their assertions. Verify with tests: Spike → Task from a saved mapping, default labels on every issue, the preflight message naming "Settings → Jira mapping → Spike", and the Data Center Epic Link message
- [x] 4.2 Add `mapping_version` and `mapping_json` to `runs` (in place), record them on start, pin the snapshot on resume once anything has been created, refresh it while nothing has, accept `use_current_mapping` on resume (re-pin to the active mapping), keep `mapping_history`, and expose `mapping_version`, `mapping_versions` and `active_mapping_version` on `RunView`. Verify with tests: a mapping edited mid-run doesn't change the remaining requests, resuming with the current mapping after a mapping failure completes on the new version and lists both versions, fixing the mapping after a failed preflight completes on the new version, and a legacy run with no snapshot still resumes
- [x] 4.3 Update the target-environment runbook: J2 and J3 set the mapping through a documented `curl` GET/PUT sequence; J7, J8, U3 and U4 change mapping values through Settings or its API without a restart, and J8 and U3 resume with the current mapping; the rules mention the seed-only variables and the startup warning. Verify every command in the changed checks against the implemented API shapes

## 5. Settings UI

- [x] 5.1 Add the API types and client calls, the `/settings` and `/settings/:document` routes, the header link, and the `useSettingsDocument` hook (load, save, restore, diff, conflict state), plus fake API support for settings. Verify with hook tests: a save sends `base_version` and the author, a 409 exposes the current version, and a 422 keeps the local edits
- [x] 5.2 Implement the Settings page: tabs, the text editors with placeholder help, the Jira mapping form, the author field remembered in `localStorage` (storage failures tolerated), an optional note, and Save disabled while unchanged or without an author. Verify with component tests: open from the header, author remembered, an invalid prompt shows the named problem and keeps the text, the conflict offers to load the newer version, and the mapping form saves typed fields
- [x] 5.3 Implement the history list, the version view, the diff against the previous or active version (added and removed lines marked), and restore with confirmation. Verify with component tests: diff markings, a restore adds "Restored version N" at the top and loads that content, and a cancelled confirmation does nothing
- [x] 5.4 Show the provenance line on the Tickets step, mentioning mixed versions, from the draft's proposal records. Pass `draft_id` in the UI's proposal calls. On the Results step, show the mapping versions used, and offer "Resume with current mapping (vN)" when the active version differs. Verify with component tests: the single-version text, the mixed-versions text, and the resume option sending `use_current_mapping`

## 6. Docs and integration check

- [x] 6.1 Add check U5 (the Settings page: edit, invalid save, conflict, diff, restore, and a proposal showing the new version) to `docs/TARGET_ENVIRONMENT_CHECKS.md` and its results table, and add a Settings section to the README's frontend part. Verify the check's labels and messages match the implemented UI
- [x] 6.2 Run an end-to-end backend test: seed, save a rules version and a mapping version over HTTP, propose with the fake model (the new rules are in the prompt and the versions are recorded on the draft), plan and run against the mocked Jira (Spike → Task and default labels present, `mapping_version` recorded), edit the mapping mid-run, and resume with the pinned mapping. Then run the full backend suite, `npm run check`, `npm test`, the build and `openspec validate add-settings-versioning --strict`, and verify all pass

## Workflow follow-up

- Deferred to the target environment: check U5 and the updated J and U checks in `docs/TARGET_ENVIRONMENT_CHECKS.md`.
- After review, archive with `openspec archive add-settings-versioning`.
