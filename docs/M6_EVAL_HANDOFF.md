# Milestone 6 hand-off: compare proposals with the team's real Jira backlogs

**Status:** not started. Milestones 1–5 are done and archived under `openspec/changes/archive/`.

**For:** the next agent or developer, working on a machine that has:
- the real vLLM server
- **read** access to the team's Jira
- 3 real past PRDs, whose backlogs the team already created in Jira by hand

**Goal (PROJECT_GOAL §12.6):** run past PRDs through Spec-to-Backlog, compare each proposed backlog with how the team actually split that PRD in Jira, and use the result to tune the prompts and rules in **Settings**. The success target is a backlog a tech lead can accept in under 15 minutes.

Read this whole file before starting. Decisions already made with the user are marked **(decided)**.

---

## 1. What to build

An **eval command**, `python -m spec2backlog.cli eval <case-dir>…`, plus a small library behind it. For each *case* (one PRD and its real epics in Jira), it:

1. **Proposes** a backlog for the PRD with the **active Settings versions** and the real model. It reuses `ProposalService` with `StoredTemplateSource`, exactly as the app does, and runs both passes like the CLI's `propose`.
2. **Reads the team's actual backlog from Jira**, read-only, starting from the epic keys listed for the case **(decided: ground truth comes from Jira via epic keys)**: the epics, their child issues and the sub-tasks.
3. **Compares** the two (section 4) and **writes a report**: Markdown for people, JSON for tools.
4. **Records provenance:** the model, the Settings versions (rules, both prompts), the time, and the case. Reports from different Settings versions can then be compared, which is the prompt-tuning loop.

It never writes to Jira and never creates issues. If a case is run again with other Settings versions, both reports are kept.

Work through OpenSpec, as the earlier milestones did:
1. `openspec-propose` a change, for example `add-backlog-eval`, with capabilities such as `backlog-eval`.
2. Apply it.
3. Archive it.

The project rules in `openspec/config.yaml` and `INTERVIEW_DECISIONS.md` apply, notably:
- Ask before adding dependencies.
- Tests never call real Jira or vLLM.
- Secrets stay in `.env`.
- Commit directly on `main`, and only when asked.

## 2. Inputs: one folder per case

```
eval/                                  # git-ignored: PRDs and Jira data are internal
  cases/
    expense-receipts/
      prd.md                           # the PRD as the TL would paste it
      case.json
```

`case.json`:

```json
{
  "name": "expense-receipts",
  "project_key": "LM",
  "epic_keys": ["LM-8800", "LM-8805", "LM-8811"],
  "extra_instructions": null,
  "notes": "Q3 2026 PRD; the team merged OCR into the capture epic"
}
```

- Jira keys look like `LM-8888`: two-letter project keys, then a sequential number. Never build or parse keys in code; take them from the case file and from Jira's responses.
- Add `eval/` to `.gitignore`. The PRDs, the Jira content and the reports must not be committed.

## 3. Reading the actual backlog from Jira (read-only)

Extend `backend/src/spec2backlog/jira/client.py`. It already handles authentication per flavor, `Retry-After`, errors without secrets, and `search_path` per flavor.

### 3.1 New read methods
- **`get_issue(key, fields)`:** `GET /rest/api/2/issue/{key}?fields=…`.
- **`search(jql, fields)`:** must **paginate**. The existing `search_by_label` does not, because runs stay small.
  - **Cloud** (`GET /rest/api/2/search/jql`): pass `nextPageToken` from each response until it is absent.
  - **Data Center** (`GET /rest/api/2/search`): use `startAt` and `maxResults`, and stop at `total`.

### 3.2 Children of an epic
- **Cloud:** `parent = LM-8800`.
- **Data Center:** `"Epic Link" = LM-8800`, or `cf[<id>] = LM-8800` using the numeric part of the active Jira mapping's `epic_link_field`.

### 3.3 Sub-tasks
Read each child's `fields.subtasks`, or search `parent = <child key>`.

### 3.4 Fields to read
`summary`, `issuetype` (name), `status` (name), `labels`, `issuelinks`, and the story points field from the active mapping (`story_points_field`), if it is set.

Do **not** read or store descriptions in reports by default (privacy, see section 6). If the comparison later needs them, make it an explicit option.

### 3.5 Turning Jira data into the backlog model
- **Issue types:** map Jira issue type names back to Story, Task, Spike or Bug with the **inverse of the active Jira mapping**. A name that maps to nothing goes into `unmapped_types` in the report.
- **IDs:** give the real issues local IDs in Jira order (E1, E1-T1, E1-T1-S1), keeping the Jira key alongside.
- **Dependencies:** take them from links of the mapping's `link_type`. "X blocks Y" means Y depends on X. **Check the link direction against check J6's result first.**

### 3.6 Read-only guard
Wrap the client so the eval path can only send `GET` requests, and test that a write attempt raises.

## 4. The comparison

Two backlogs for the same PRD: **P**, the proposal, and **A**, the actual one.

### 4.1 Matching
- **Similarity:** summaries are compared with the same normalization and **bigram Dice similarity** as the review warnings in `frontend/src/model/warnings.ts`. Port it to Python and keep both implementations giving the same values, with a shared table of test cases.
- **Epics:** match P's epics to A's with an optimal one-to-one assignment on similarity. Use a greedy assignment on sorted pairs (simplest), or the Hungarian algorithm only if it needs no new dependency. A pair counts as matched at a similarity of at least `EVAL_MATCH_THRESHOLD` (default 0.5). This is deliberately lower than the near-duplicate threshold, because the aim here is "same topic", not "same text".
- **Tickets:** match tickets the same way, across the whole backlog. Then mark whether each matched pair is also under matched epics (**placement**).

### 4.2 Metrics, per case

| Metric | Meaning |
|---|---|
| Epic counts | Number of epics in P and in A. |
| Epic recall / precision | Matched epics divided by A's epics, and by P's epics. |
| Ticket counts | Number of tickets in P and in A, by type (Story/Task/Spike/Bug). |
| Ticket recall / precision | Matched tickets divided by A's tickets, and by P's tickets. |
| Placement | Matched tickets whose epics are also matched to each other, divided by matched tickets. |
| Granularity | Tickets per epic (mean, min, max) in P and in A, and the ratio of P's total to A's total tickets. |
| Sub-tasks | Sub-tasks per ticket in P and in A. |
| Story points | Total points in P and in A, and the per-ticket difference for matched pairs. Only when both sides have points. |
| Dependencies | Among matched tickets, how many of A's "blocks" links P also has, and how many P adds. |
| Unmatched | Lists of P's tickets with no match (possible invention) and of A's tickets with no match (possible gaps), with summaries. |
| Open questions | How many P raised. |
| Warnings | P's review-warning count, using the active review checks. |

Lexical similarity is only a rough signal. The report must also produce a **review sheet** for the TL: a table with one row per matched or unmatched epic and ticket, with empty columns "Right granularity? (y/n)", "Would keep as-is? (y/n)" and "Note". The tuning decisions come from that sheet, not from the numbers alone.

**Variance:** offer `--repeat N` (default 1) to propose N times and report the mean and range of each metric. The model is not deterministic, even at temperature 0.2.

## 5. Outputs

```
eval/runs/<UTC timestamp>-<case name>/
  report.md          # summary table, metrics, unmatched lists, review sheet
  report.json        # every metric and match with similarity scores, plus provenance
  proposed.json      # P as a Backlog (schema/backlog.py), with Settings versions and model
  actual.json        # A in the same shape, with the real Jira keys alongside
eval/runs/summary.md # one row per run: case, time, model, rules/prompt versions, key metrics
```

**Provenance** in `report.json`:
- the model (`VLLM_MODEL`)
- `rules`, `prompt_epics`, `prompt_tickets` and `review_checks` versions
- the Jira mapping version
- `EVAL_MATCH_THRESHOLD`
- the case's epic keys
- the app commit (`git rev-parse --short HEAD` when available)

## 6. Constraints

- **Read-only Jira (decided).** No creates, no edits, no comments. Enforce it in code (section 3.6).
- **Privacy:**
  - PRD text, Jira content and reports stay on the machine, under the git-ignored `eval/`.
  - Logs follow the existing rule in `logging_setup.py`: only IDs, counts, keys, versions, statuses and durations, never summaries, descriptions or PRD text.
  - Add eval events (for example `eval.case done` with metrics as numbers) and extend the existing no-content log test to cover the eval path.
- **Settings are the knobs.** Tune by saving new versions in **Settings** (the rules, the two prompts, the review checks), never by editing `prompts/` or `rules/`, which only seed version 1.
- **No new dependencies without asking.** Everything above is possible with the standard library and the existing stack.

## 7. Tests to write first, offline

- **Jira reading:** with `respx`, extend `tests/jira_helpers.py`'s `FakeJira` with epics, children, sub-tasks, links and pagination, for both flavors.
  - Cloud returns `nextPageToken` across 2 pages.
  - Data Center pages with `startAt`.
  - Data Center finds children by Epic Link.
  - The inverse type mapping works, and an unknown type ends up in `unmapped_types`.
  - A write attempt through the read-only guard raises.
- **Comparison, pure functions:**
  - Identical backlogs give recall and precision of 1.
  - A renamed epic still matches above the threshold.
  - A split ticket (one actual ticket against two proposed) shows as one match plus one unmatched proposal.
  - A moved ticket counts as matched but misplaced.
  - Dependencies are counted in the "blocker blocks dependent" direction.
  - The Python similarity gives the same values as the TypeScript one on a shared table.
- **The command end to end:** the fake LLM from `tests/fixtures/sample_fake_responses.json` against a `FakeJira` whose "actual" backlog is a modified `sample_backlog.json`. The reports are written with the expected metrics, and nothing is written to Jira.
- **Privacy:** across an eval run, the logs contain no PRD marker and no summaries.

## 8. Running it on the real machine

Once the tests pass:

1. **Prepare the machine:** the runbook's sections P, V and J are done. In particular, J6 has confirmed the link direction and J2/J3 the Jira mapping.
2. **For each of the 3 PRDs:**
   1. Get the epic keys from the TL who split it.
   2. Write `eval/cases/<name>/case.json` and `prd.md`.
3. **Baseline:** run `python -m spec2backlog.cli eval eval/cases/* --repeat 3`.
4. **Review:** go through each `report.md` review sheet with the TL.
5. **Tune:** change the rules or prompts in **Settings**, giving each change a note that says what it is meant to improve. Re-run, and compare `eval/runs/summary.md` rows across Settings versions. Restore a version in Settings if a change made things worse.
6. **Record the outcome** in `INTERVIEW_DECISIONS.md` or a new `docs/EVAL_RESULTS.md`:
   - which Settings versions are now the baseline
   - the metrics before and after
   - what the TLs said

   Commit only the document, never `eval/`.

## 9. Pointers into the code

| Need | Where |
|---|---|
| Two-pass proposal, one Settings snapshot per call | `backend/src/spec2backlog/proposal/service.py`, `versions/source.py` |
| CLI structure (`propose`, seeding, versions printed to stderr) | `backend/src/spec2backlog/cli.py` |
| Jira client (auth, retries, errors, per-flavor search path) | `backend/src/spec2backlog/jira/client.py`, `jira/flavors.py` |
| Active Jira mapping (issue type names, fields, link type) | `versions/mapping.py`, and `active_mapping()` in `main.py` |
| Review warnings (similarity, normalization, thresholds) | `frontend/src/model/warnings.ts`, `versions/review_checks.py` |
| Backlog model | `backend/src/spec2backlog/schema/backlog.py` |
| Logging helpers and the no-content rule | `backend/src/spec2backlog/logging_setup.py`, `tests/test_logging.py` |
| Fake Jira for tests | `backend/tests/jira_helpers.py` |
| Real-machine checks still open | `docs/TARGET_ENVIRONMENT_CHECKS.md` |
