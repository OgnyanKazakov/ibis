# Project Goal Interview — Decisions

Date: 2026-12-01. These answers refine `PROJECT_GOAL.md`. Where they conflict, this file wins.

## Resolved open questions (PROJECT_GOAL §13)

| Topic | Decision | Implication |
|---|---|---|
| Jira deployment | **Both Cloud and Data Center** must work | Jira layer needs a `JiraBackend` interface with Cloud (REST v3, `parent`, email + API token) and DC (REST v2, Epic Link custom field, PAT) adapters. Add `JIRA_FLAVOR=cloud\|datacenter` plus DC auth env vars. Both adapters are mocked in tests. |
| Create identity | **Service account** | One token in `.env`, as in §9. No OAuth and no per-user tokens. |
| Model | **Qwen 3.8 27B** on vLLM (separate machine) | The default prompts target this model. It stays swappable via `VLLM_MODEL`. Confirm `--max-model-len` ≥ 32k. |
| PRD size | **Medium, 5–15 pages (~8–20k tokens)** | Fits 32k, but Pass 2 should send each epic plus the relevant spec context rather than relying on headroom. Add a token-budget check before each call. |

## Scope and convention decisions

- **Jira fields:** only **labels** are required beyond summary and description. Components and sprint/fix version stay out of the MVP.
- **Story points:** keep `estimate_points` in the schema. Write it to Jira **only if** a story-points field ID is configured (e.g. `JIRA_STORY_POINTS_FIELD`). Otherwise show it in the UI only.
- **Breakdown rules (§8):** make them **editable**. Rules live in a config or rules file that is injected into the prompts, not hard-coded.
- **Issue types:** Story / Task / Spike / Bug **plus Sub-tasks** (Epic → Ticket → Sub-task).
  - Sub-tasks are generated **in Pass 2**, nested inside each ticket in the same per-epic call.
  - Schema: add a `subtasks: list[Subtask]` field to `Ticket`.
  - Create order: epics → tickets (with `parent` = epic) → sub-tasks (with `parent` = ticket) → "blocks" links. Idempotency and resume must cover sub-tasks.
  - The UI tree gains a third level. Warnings should cover sub-tasks too (e.g. empty summary, duplicates).
- **Open questions:** **display them prominently only**. There is no answer-and-regenerate step and no Jira creation for them in the MVP.
- **Users and access:** a few TLs/architects over **VPN only**. No app login.

## Primary user: tech lead / architect (overrides PROJECT_GOAL.md, which says "PM")

- PMs write the PRD elsewhere and **do not use the tool**. The **TL/architect** pastes the PRD and does the whole flow: propose → review/edit → dry-run → create. Developers then work the Jira tickets.
- Single-user flow: no inbox, handoff or PM approval step. "PM approval" in PROJECT_GOAL.md means **TL approval**.
- Success metric becomes: a TL turns a typical PRD into a clean, correctly linked backlog in under 15 minutes.

## Settings UI (architect-tweakable)

- A **Settings** area for editing:
  - **Breakdown rules:** epic/story sizing, max points, Task vs Spike, tickets-per-epic limits, and similar.
  - **Prompts:** system prompts for the epic pass and the ticket pass.
  - **Jira mapping:** issue type names, story-points and Epic Link field IDs, default labels.
- Model parameters are **not** editable in the UI. They stay in `.env`.
- **Access:** open to everyone on the VPN. Each save asks for a free-text author name.
- **Storage:** **versioned in SQLite**. Each save creates a new version (author, timestamp, diff view) and can be rolled back in one click. Every backlog run records the rule, prompt and mapping versions it used (this feeds the milestone 6 eval).
- `.env`, `prompts/` and `rules/` provide the **seed** first version. After that, the stored versions win.
- No separate sandbox or preview: the architects are the users, so save = live for the next run.

## Gaps to plan around

- **No sample PRDs or sandbox Jira yet.** Milestone 1–5 work relies on a synthetic sample PRD, the fake LLM client, and mocked Jira (Cloud and DC). Acceptance criterion 4 (real test Jira) and milestone 6 (eval on 3 real PRDs) are **blocked** until both exist.
- Still to confirm. Each item is an env setting with a default, so confirming it needs no code change:
  - Served model name → `VLLM_MODEL`. Context window → `VLLM_MAX_CONTEXT_TOKENS` (default 32768).
  - Jira issue type names → `JIRA_ISSUE_TYPE_EPIC|STORY|TASK|SPIKE|BUG|SUBTASK` (defaults `Epic`, `Story`, `Task`, `Spike`, `Bug`, `Sub-task`). If Spike doesn't exist, set `JIRA_ISSUE_TYPE_SPIKE=Task`.
  - Data Center Epic Link field ID → `JIRA_EPIC_LINK_FIELD`. Story points field ID → `JIRA_STORY_POINTS_FIELD`.
- **Real-system runs happen elsewhere.** The dev machine has no access to the vLLM box or to Jira. All verification here uses the fake LLM client and mocked HTTP. Runs against the real vLLM server and the real Jira (acceptance criterion 4, milestone 6 eval) are done later in the target environment.
