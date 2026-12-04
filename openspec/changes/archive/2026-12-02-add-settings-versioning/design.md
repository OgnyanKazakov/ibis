# Design

## Context

- **Prompts and rules:** `ProposalService` gets prompts and rules through `TemplateSource`. In production that is `FileTemplateSource`, which reads `prompts/*.md` and `rules/breakdown.md` on every call. It was put there in milestone 2 as the swap point for this change.
- **Jira mapping:** the issue type names, the story points / Epic Link / Epic Name field IDs and the link type are read straight from `Settings` in `jira/plan.py`, `jira/flavors.py` and `jira/runner.py`.
- **Storage:** runs and drafts share one SQLite file, created by `storage/db.py`, which already migrates tables and columns in place.
- **Dependencies:** no new ones. The project rule is to ask first, and none are needed here.

## Goals / Non-Goals

**Goals:**
- An edit in Settings is live for the next proposal or run, is attributed, and can be undone with one click.
- Every proposal and run can be traced to the exact versions it used.
- A run that has started creating issues is never changed by a later mapping edit.

**Non-Goals:**
- Merging concurrent edits. Stale saves are rejected, as with drafts.
- Per-project mappings. One mapping applies to every project, as today.
- Editing model parameters or Jira credentials.
- Authentication: anyone on the VPN may edit, and the author is a free-text name.

## Decisions

### D1. One table for all documents, one version sequence per document
The new table, created in `storage/db.py`:

```
config_versions(document TEXT, version INTEGER, content_json TEXT, author TEXT, note TEXT,
                created_at TEXT, PRIMARY KEY (document, version))
```

- **Content:** text documents store a JSON string, and the mapping stores a JSON object. One shape serves all four documents.
- **Saving:** a save inserts `base_version + 1` inside a transaction, after checking that `base_version` is the current maximum. The primary key makes a concurrent double insert fail, and that failure is reported as stale (409), so there is no lost update.
- **Active version:** the maximum `version` of a document. There is no separate "active" flag to keep consistent.
- **Size limit:** content is capped at 200 KB per version (413).

*Alternative:* one row per save holding all four documents. Rejected: it would version a prompt every time the mapping changes, and make "which rules version" ambiguous in history.

### D2. `JiraMapping` replaces direct reads of `Settings`
A Pydantic model in `config/mapping.py`:

```
issue_types: {Epic, Story, Task, Spike, Bug, Sub-task} -> str (each non-empty)
story_points_field / epic_link_field / epic_name_field: "" | customfield_<digits>
link_type: str (non-empty);  default_labels: list[str] (sanitized like other labels)
```

- `build_plan(backlog, settings, mapping)`, `flavor_for(settings, mapping)` and `JiraRunService` take a mapping.
- `Settings` keeps only what the mapping cannot: the flavor, the URL, the credentials, and the seed values.
- `Settings.jira_missing_settings()` stays for credentials. The Data Center Epic Link check moves to the mapping, and its message reads "Settings → Jira mapping → Epic Link field".
- Preflight messages name the Settings field through a fixed table (`Spike` → "Settings → Jira mapping → Spike").

### D3. Seeding at startup, with drift warnings
`ConfigStore.seed(settings, content_root)` runs in `create_app` and in the CLI:
- For each document without versions, it inserts version 1 with author `seed` and note "Seeded from <file or .env>".
- A missing seed file raises `TemplateError` naming it, so startup fails, as the spec requires.

After seeding, the active mapping is compared with the seed values from `Settings`. Each differing variable is logged once at WARNING:

> JIRA_ISSUE_TYPE_SPIKE=Task differs from the active Jira mapping (Spike: "Spike"); change it in Settings → Jira mapping.

Only names and non-secret values are printed: mapping values are type names and field IDs, never secrets.

### D4. A snapshot per proposal call
`TemplateSource` gains `snapshot() -> TemplateSnapshot(rules, prompt_epics, prompt_tickets, versions)`.
- **`StoredTemplateSource`** reads the three active versions in one database transaction.
- **`FileTemplateSource`** returns `versions=None`. It stays for tests and for prompt work outside the app.

`ProposalService.propose_epics` / `propose_tickets` take one snapshot at the start and use it for every model call in that request, so all epics in a pass-2 request share the same versions. The results carry `versions` (rules, prompt) and the model name.

*Alternative:* reading the version and the content separately. Rejected, because a save in between could mismatch them.

### D5. Provenance records in their own table
The new table:

```
proposal_events(id, draft_id NULL, pass, epic_ids_json, rules_version, prompt_version,
                model, created_at)
```

- **Writing:** the proposal API records one row per request after the model returned, including partial pass-2 results. A request rejected before any model call (422, 413, 404 draft) records nothing.
- **Request field:** both proposal requests accept an optional `draft_id`. An unknown draft is 404 before any model call.
- **Reading:** `GET /api/drafts/{id}` gains `proposals`, newest first. As with runs there is no foreign key, so deleting a draft keeps its records for the milestone 6 eval.

### D6. Runs record and pin their mapping
`runs` gains `mapping_version INTEGER NULL` and `mapping_json TEXT NULL`, added in place.
- **On start:** a run stores the active version and its content.
- **In `_execute_locked`:**
  - If no item is `created`, take the active mapping, overwrite the snapshot and version, and build the plan from it. This covers a failed preflight, a run that never started, and legacy runs.
  - Otherwise, build the plan from the stored snapshot. Legacy runs without a snapshot fall back to the active mapping, as they do today.
- **Why it is safe:** the plan's step order depends only on the backlog. The mapping changes field values, never the number or order of steps, so item ordinals stay aligned even when the snapshot is refreshed.
- **Opting in to the current mapping (decided with the user during apply):** a mid-run failure is often mapping-related, for example a field that isn't on a create screen. Fixing it in Settings must be able to rescue the run, or the only way out is a new run that duplicates the epics already created. So resume accepts `use_current_mapping`. When it is true, the run re-pins to the active mapping before planning. The default stays pinned, so nobody changes a half-finished run by accident.
- **Reported versions:** `runs.mapping_history` (JSON) lists every version the run was pinned to, in order. `RunView` carries `mapping_version` (the current pin), `mapping_versions` (the history) and `active_mapping_version`, so the UI knows when to offer the opt-in. `Plan` carries `mapping_version`.

### D7. Diffs with `difflib`
`GET /api/settings/{doc}/diff?from=a&to=b` returns `[{op: "equal"|"add"|"remove", text}]`:
- **How lines are compared:** built from `difflib.SequenceMatcher` on the lines of both versions. A `replace` opcode is emitted as its removed lines followed by its added lines.
- **The mapping** is diffed as `json.dumps(content, indent=2)`, which puts one field per line.
- **The UI** renders the ops directly, so no frontend diff library is needed.

### D8. Validation reuses the template renderer
A prompt is valid when:
- `render()` succeeds with placeholder values for its allowed set (this catches unknown placeholders and unmatched braces)
- its required placeholders are present
- it is non-empty after stripping HTML comments

Rules must be non-empty. Errors come back as `{error: "invalid_settings", problems: [{field, message}]}` with 422. For the mapping, `field` is the Pydantic location (for example `story_points_field`, `issue_types.Spike`).

### D9. API shapes
- **`GET /api/settings`:** `[{document, version, author, created_at, note}]`.
- **A version:** `{document, version, content, author, note, created_at}`, where `content` is a string, or a mapping object for `jira_mapping`.
- **Save:** `PUT /api/settings/{doc}` `{base_version, author, note?, content}` → 201 with the new version. Errors: 409 `{error: "settings_conflict", current}`, 422 `invalid_settings`, 413 when too large.
- **Restore:** `POST …/versions/{n}/restore` `{base_version, author}` → 201. It is stale-checked the same way.

### D10. Settings UI
- **Routes:** `/settings` and `/settings/:document`, added to the existing router, and served by the backend's index fallback.
- **Header:** gains a "Settings" link.
- **Layout:** one component per tab, sharing a `useSettingsDocument(doc)` hook that loads the active version and the history and handles save, restore and diff.
- **Editors:** text documents use a monospace `<textarea>`. The mapping uses a form with 6 type inputs, 3 field-ID inputs, the link type, and default labels as comma-separated text.
- **Saving is explicit:** there is no autosave in Settings, because each save creates a live version.
- **Author name:** kept in `localStorage` under `s2b.author`, with every read and write wrapped in try/catch so the page works without storage.
- **Diff view:** lines prefixed `+`/`−` with classes and `aria-label` "added"/"removed", so tests and screen readers can tell them apart.
- **Restore** confirms with `window.confirm`, like the other confirmations.

### D11. CLI and runbook
- **CLI:** `cli propose` builds a `StoredTemplateSource` on `DATABASE_PATH`, seeding first, and prints the versions used to stderr. `--fake-responses` runs are unchanged apart from that.
- **Runbook:** J2 and J3 now set the mapping with a documented `curl` sequence: GET the active mapping, edit it, then PUT it with `base_version`. J7, J8, U3 and U4 change mapping values the same way, with no backend restart for mapping changes. A new check, U5, covers the Settings page: edit, invalid save, conflict, diff and restore.

## Risks / Trade-offs

- **[BREAKING: `.env` mapping values stop applying after the first start]** → Mitigations:
  - a startup warning names each differing variable and points to Settings
  - the README "Still to confirm" list and the runbook say so explicitly
  - `.env.example` comments mark these values as "seed only"
- **[Anyone on the VPN can change live prompts]** → This was decided. Every version is attributed, can be diffed, and is one click from rollback.
- **[A valid but poor prompt degrades proposals]** → The proposal records show which version produced which backlog, and restore is immediate. Prompt quality is evaluated in milestone 6.
- **[Refreshing the snapshot for runs with nothing created could surprise someone who expects pinning]** → This is intended, and needed for "fix the mapping, then resume". It is stated in the spec and in the run view, which shows the mapping version.
- **[Hand-written TS types for the new shapes]** → They are covered by component tests against the fake API, which uses the same shapes as the backend tests.

## Migration Plan

1. **Existing databases:** on first start of the new version, `init_db` creates `config_versions` and `proposal_events`, adds the two `runs` columns, and seeding creates version 1 of each document from the current files and `.env`. Behaviour is unchanged until someone saves in Settings.
2. **Rollback to the previous release:** the new tables and columns are ignored. That release would read the mapping from `.env` again, so anything changed only in Settings would need to be copied back into `.env`.
