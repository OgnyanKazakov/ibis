# Project Goal: Spec-to-Backlog (local LLM)

## 1. Goal

Build an internal tool where a Product Manager pastes a feature spec (PRD), reviews an AI-proposed breakdown into **Jira Epics and tickets**, edits it, and creates the approved backlog in Jira with one click.

The LLM runs **locally on our own vLLM server** (separate machine). No spec text leaves our network except the final approved tickets that are written to Jira.

**Success =** a PM turns a typical PRD into a clean, correctly linked Jira backlog in under 15 minutes, with no manual ticket-by-ticket creation.

## 2. Core design principle

> **The model plans. Code executes.**

- The LLM only **proposes** a backlog as schema-validated JSON (vLLM structured outputs).
- The LLM **never** calls Jira directly. No agent tool-calling loops.
- Ticket creation is deterministic backend code that runs **only after PM approval**.

Why: local models are unreliable at long tool-call chains. In vLLM, `tool_choice="auto"` does not enforce the tool schema unless `strict: true` is set (and older versions ignore `strict`), so arguments can come back malformed. Structured outputs are enforced and reliable.

## 3. Architecture

```
PM Web UI ──► Backend API ──► vLLM server (OpenAI-compatible /v1, separate machine)
                  │
                  └──► Jira (REST API; Atlassian Rovo MCP optional later)
```

- **vLLM box:** model serving only. No Jira credentials, no internet access needed.
- **Backend:** the only component holding Jira credentials. Orchestrates propose → approve → create.
- **UI:** paste spec, view and edit the tree, approve, see results with links.

## 4. Suggested stack (Claude Code may propose alternatives in the plan)

- Backend: Python 3.12, FastAPI, Pydantic v2, `openai` client (pointed at vLLM), `httpx` for Jira.
- Frontend: React + Vite + TypeScript (simple; no design system needed for MVP).
- Storage: SQLite (drafts, run history, created issue keys).
- Tests: pytest. Jira is mocked in tests (e.g. `respx`); there is a fake LLM client for deterministic tests.
- Packaging: Docker Compose for backend + frontend. vLLM runs externally.

## 5. Functional scope (MVP)

### 5.1 Input
- PM pastes spec text (markdown or plain text). Confluence and URL import are **out of scope** for MVP.
- PM selects the Jira project (list fetched from Jira) and optionally adds extra instructions (e.g. "mobile only, skip backend").

### 5.2 Propose (two-pass)
1. **Pass 1 (Epics):** the LLM returns 2–8 epics, each with goal, scope, out-of-scope, and acceptance criteria.
2. PM may edit, delete or add epics before continuing.
3. **Pass 2 (Tickets per epic):** one LLM call per epic returns its stories/tasks, run in parallel with a concurrency limit.
4. Every response is validated against the Pydantic schema. On a validation failure, retry once with the error message appended, then surface the error to the user.

### 5.3 Review & edit
- Tree view: Epic → Tickets. Inline edit of all fields; add, delete, reorder; move a ticket between epics.
- Show warnings from deterministic checks:
  - more than 12 tickets in one epic, or an epic with no tickets
  - a ticket with no acceptance criteria
  - duplicate or near-duplicate summaries
  - a `depends_on` reference to a missing ticket, or a dependency cycle
- The draft auto-saves to SQLite.

### 5.4 Create in Jira
- **Dry-run** mode shows exactly which API calls would be made.
- Create order: epics first, then child tickets with `parent` set to the epic key, then issue links for `depends_on` ("blocks").
- **Idempotent:** store the mapping of local ID → Jira key as each issue is created. A retry skips issues that already exist and never creates duplicates.
- **Partial failure:** stop, show what was created (with links) and what failed, and allow a resume.
- Results screen lists every created issue with a link.

## 6. Data schema (starting point; adjust to our Jira fields)

```python
class Ticket(BaseModel):
    local_id: str                      # e.g. "E1-T3", used for dependencies
    type: Literal["Story", "Task", "Spike", "Bug"]
    summary: str = Field(max_length=120)   # starts with a verb
    description: str                   # context + what to build
    acceptance_criteria: list[str] = Field(min_length=1)  # Given/When/Then preferred
    estimate_points: Literal[1, 2, 3, 5, 8] | None
    labels: list[str] = []
    depends_on: list[str] = []         # local_ids

class Epic(BaseModel):
    local_id: str                      # e.g. "E1"
    summary: str = Field(max_length=120)
    goal: str
    in_scope: list[str]
    out_of_scope: list[str]
    acceptance_criteria: list[str]
    tickets: list[Ticket] = []

class Backlog(BaseModel):
    project_key: str
    epics: list[Epic]
    open_questions: list[str]          # gaps or ambiguities the model found in the spec
```

`open_questions` is important: the model must list missing or ambiguous requirements instead of inventing them. The UI shows these prominently.

## 7. Prompting

- Base the system prompt on Atlassian's open-source **spec-to-backlog** skill (`github.com/atlassian/atlassian-mcp-server`, Apache-2.0; keep attribution), adapted to:
  - take pasted text instead of a Confluence page
  - output only JSON matching the schema
  - apply our team rules (section 8)
- Keep prompts as versioned files in `prompts/` (`epics.md`, `tickets.md`), not inline strings.
- Include the field-level schema description in the prompt. vLLM recommends this even when output is constrained.

## 8. Breakdown rules (team conventions — to be confirmed by PM)

- Epic = a deliverable user-facing outcome that fits in ~1–3 sprints.
- Story = vertical slice completable by one dev in ≤ 1 sprint (≤ 8 points); split if bigger.
- Separate enabling/technical work into Tasks; use a Spike for unknowns.
- Every ticket has testable acceptance criteria.
- Never invent requirements; put gaps in `open_questions`.

## 9. Configuration

```
VLLM_BASE_URL=http://vllm-box:8000/v1
VLLM_API_KEY=...
VLLM_MODEL=...                # served model name
JIRA_BASE_URL=https://<site>.atlassian.net
JIRA_EMAIL=...                # owner of the API token
JIRA_API_TOKEN=...
JIRA_DEFAULT_PROJECT=...
LLM_MAX_CONCURRENCY=4
```

On the vLLM side (not built by this project, documented in the README): `--max-model-len` ≥ 32k, `--api-key` set, structured outputs enabled (on by default).

## 10. Non-goals (MVP)

- No autonomous agent and no direct LLM → Jira tool calls.
- No Confluence/URL import, no file upload (PDF/DOCX). Candidates for phase 2.
- No editing of existing Jira issues; create-only.
- No multi-tenant auth. Single team, behind company SSO or VPN.

## 11. Acceptance criteria for the project

1. Given a sample PRD, the tool produces a schema-valid backlog with epics, tickets and open questions.
2. A PM can edit everything in the UI and the draft survives a page reload.
3. Dry-run shows the exact create plan.
4. Create produces epics with correctly parented children and "blocks" links in a test Jira project.
5. Re-running create after a simulated mid-run failure creates no duplicates.
6. The vLLM base URL and model are swappable via env without code changes.
7. Unit tests cover the schema, validation checks, Jira payload building, idempotency and resume. Tests make no real network calls.
8. The README covers setup, env vars, vLLM requirements and the Jira token scopes needed.

## 12. Milestones

1. **Skeleton:** repo layout, FastAPI, config, fake LLM client, Pydantic schema, tests running.
2. **LLM layer:** vLLM client with `response_format: json_schema`, two-pass propose, retry-on-invalid, prompt files.
3. **Jira layer:** REST client (projects list, create issue, set parent, link issues), dry-run, idempotent create + resume.
4. **UI:** paste → epics review → tickets review → dry-run → create → results.
5. **Hardening:** validation warnings, error states, logging, Docker Compose, README.
6. **Eval:** run 3 real past PRDs, compare against how the team actually split them, tune prompts.

## 13. Open questions (resolve before or during milestone 3)

- Jira **Cloud or Data Center**? (Parent linking differs: Cloud uses `parent`; Data Center often uses the "Epic Link" custom field.)
- Which issue types and **required fields** does the target project have (components, story points field ID, custom fields)?
- Should tickets be created as the PM (per-user token/OAuth) or as a service account?
- Which model is served on vLLM, and with what context length?

## 14. How Claude Code should work on this

- Start with a written plan for milestone 1 and wait for approval before coding.
- Work milestone by milestone; finish each with passing tests and a short summary.
- Never call a real Jira instance or the real vLLM server from tests.
- Ask before adding dependencies beyond the suggested stack.
- Keep secrets in `.env` only (git-ignored) and provide `.env.example`.
