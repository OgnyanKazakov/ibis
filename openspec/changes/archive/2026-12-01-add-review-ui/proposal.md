# Proposal

## Why

Milestones 1–3 built the backend: proposing a backlog, planning it, and creating it in Jira. The only way to use it today is the API or the CLI, and nothing remembers a TL's work between requests. The TL needs a screen to paste a PRD, review and edit epics, tickets and sub-tasks, check the dry-run, create the backlog, and see links to the created issues. The draft must survive a page reload (acceptance criterion 2). This change is milestone 4a. The architect Settings area (versioned rules, prompts and Jira mapping) follows as milestone 4b.

## What Changes

- **Saved drafts (backend):** a draft holds the pasted PRD, project key, extra instructions, current step and the backlog being edited. Drafts are stored in SQLite and served over `/api/drafts`.
  - The backlog in a draft is saved even while it is incomplete, for example with an empty summary.
  - A revision number stops two browser tabs from silently overwriting each other.
- **Review UI (new `frontend/`, React + Vite + TypeScript):** a step-by-step flow: Spec → Epics → Tickets → Dry-run → Create → Results. It includes:
  - inline editing of every field at all three levels
  - add, delete and reorder for epics, tickets and sub-tasks
  - moving a ticket to another epic
  - choosing `depends_on` from a list of existing tickets
  - regenerating tickets for chosen epics
  - open questions shown prominently on every step
  - autosave
  - Results with Jira links, plus Resume for a partial run
- **Background Jira runs:** `POST /api/jira/runs` and `/resume` can return at once with the run in progress. The UI then polls `GET /api/jira/runs/{id}` to show progress, and a page reload during creation does not lose the run. A run can be tied to the draft it came from. The current blocking behavior stays the default, so the CLI and existing clients are unchanged.
- **Serving the UI:** when `FRONTEND_DIST_DIR` is set, the backend serves the built UI and falls back to `index.html` for paths outside `/api`. In development, the Vite dev server forwards `/api` to the backend.
- **Frontend dev dependencies (approved):** vitest, @testing-library/react, @testing-library/user-event, jsdom. Runtime dependencies are only react and react-dom. There is no router, state library or UI kit.

## Capabilities

### New Capabilities
- `draft-storage`: saving, loading, listing and deleting TL drafts, protected against stale writes by a revision number, with the Jira runs started from each draft.
- `review-ui`: the browser flow from pasted PRD to created backlog: steps, editing operations, autosave and restore, error display, and the results view.

### Modified Capabilities
- `jira-creation`: runs can execute in the background with progress read by polling, and a run can record the draft it came from.
- `backend-service`: a new `FRONTEND_DIST_DIR` setting, and serving the built UI.

## Impact

- **Backend:**
  - new `storage/drafts.py` and `api/drafts.py`
  - `storage/runs.py` gets a `draft_id` column, with a migration for existing databases
  - `jira/runner.py` gets background start and resume
  - `api/jira.py` gets the `background` and `draft_id` request fields and the 202 response
  - `main.py` gets static file serving
  - No new Python dependencies: StaticFiles comes from Starlette, which FastAPI already includes.
- **Frontend:** new `frontend/` folder with `package.json`, `package-lock.json`, the Vite config with the `/api` forward, and tests. Node 24 and npm.
- **Docs:** README sections for running the UI in development and for building it, plus `FRONTEND_DIST_DIR` in `.env.example`.
- **Unchanged:** the proposal endpoints, the plan endpoint and the CLI. Runs started without `background` behave exactly as before.
- **Deferred:**
  - Milestone 4b: the Settings UI, versioned rules, prompts and mapping, and recording which versions each run used.
  - Milestone 5: review warnings for oversized epics, missing acceptance criteria, near-duplicate summaries and dependency cycles, plus Docker Compose.
