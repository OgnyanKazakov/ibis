# Design

## Context

- **Backend state:** the backend is stateless for proposals, since the edited backlog travels in each request. It keeps Jira runs in SQLite (`RunStore`, WAL, one commit per write). `POST /api/jira/runs` blocks until the run ends. Runs are serialized per run by an `asyncio.Lock` held in `JiraRunService`.
- **No frontend yet.** The stack names React + Vite + TypeScript, and dependencies beyond the stack need approval. Approved for this change: vitest, @testing-library/react (plus its required peer @testing-library/dom), @testing-library/user-event, jsdom.
- **Tests never touch a network.** Backend tests already block sockets. Frontend tests must block `fetch` the same way.

## Goals / Non-Goals

**Goals:**
- One TL can go from PRD to created backlog in the browser without losing work on a reload.
- Backlog edits are pure functions, so they are tested without rendering.
- No new Python dependencies. The UI has two runtime packages: react and react-dom.

**Non-Goals:**
- Real-time collaboration. Conflicts are detected with a revision number, not merged.
- Settings UI and versioning (milestone 4b).
- Review warnings (milestone 5).
- Visual polish, a design system, accessibility audits beyond semantic HTML and labelled inputs, and mobile layouts.

## Decisions

### D1. Drafts are a second store in the same SQLite file
A new `DraftStore` uses the same `DATABASE_PATH` and connection pattern as `RunStore`:
- **`drafts` table:** `id`, `title`, `spec_text`, `project_key`, `extra_instructions`, `step`, `backlog_json` (nullable), `revision`, `created_at`, `updated_at`.
- **Runs link back to drafts:** `runs` gains a nullable `draft_id` column. `RunStore` adds it on open when `PRAGMA table_info` shows it missing, which covers databases created by milestone 3. Its `INSERT` names its columns from now on.
- **Draft runs** are read with `SELECT id, status, created_at FROM runs WHERE draft_id = ? ORDER BY created_at DESC`. There is no foreign key, so deleting a draft leaves its runs in place, as the spec requires.

*Alternative:* a separate database file. Rejected, because it splits backup and makes the draft-to-run query cross files.

### D2. The draft backlog is stored as unvalidated JSON
`PUT /api/drafts/{id}` takes `backlog: dict | None`. The only checks are that it is a JSON object and that the request is under the size limit. The schema check happens where it matters: in `/api/propose/tickets`, `/api/jira/plan` and `/api/jira/runs`.

The size limit is a fixed 2 MB, checked on the `Content-Length` header and then on the body that was read. That is far above a 15-page PRD with a full backlog, so it needs no setting.

*Alternative:* validate with `Backlog`. Rejected: a TL clearing a summary would lose the autosave, which is the reverse of what autosave is for.

### D3. Optimistic concurrency with a revision number
The save request carries `base_revision`. The store runs `UPDATE … WHERE id = ? AND revision = ?`, and when no row is updated it re-reads the draft:
- If the draft is missing, the response is 404.
- Otherwise it is 409 with the current draft.

No lock is needed, and the outcome is the same under SQLite's single-writer rule.

### D4. Background runs: the lock is taken by the request, released by the task
When `background` is true, `start` and `resume` follow these steps:
1. **Fail fast if busy:** if the run's lock is already held, raise `RunBusyError` (409).
2. **Take the lock in the request:** acquire it with `lock.locked()` checked and then `await lock.acquire()`. Nothing is awaited between the check and the acquire, so on a single event loop this cannot race.
3. **Hand off to a task:** for `start`, first create the run record (status `pending`). Then start `asyncio.create_task(self._execute_locked(...))`, which releases the lock in `finally`. Keep a reference to the task in a set so it is not garbage collected, and remove it when done.
4. **Answer at once:** return the current `RunView` with HTTP 202.

The blocking path keeps using the same `_execute` under `async with lock`, so both paths share one implementation.

**If the process stops mid-run,** the task dies with it. The startup hook `reset_running()` already makes such runs resumable, and an `in_progress` item is reconciled on resume. There is nothing new to handle.

*Alternatives:*
- FastAPI `BackgroundTasks`: it runs after the response but is tied to the request lifecycle and cannot hold the lock across it cleanly.
- A job queue: more than a few users need.

### D5. The draft is checked by the API layer
`POST /api/jira/runs` with a `draft_id` first checks that the draft exists (404 `draft_not_found`) and only then calls the runner. The runner only stores the ID. This keeps `JiraRunService` free of drafts. `RunView` gains `draft_id`.

### D6. Serving the built UI
`Settings.frontend_dist_dir: Path | None`. A validator requires `index.html` inside it, and the error names `FRONTEND_DIST_DIR`.

When the setting is present, `create_app` registers `GET /{path:path}` after all API routers:
- A path starting with `api/` gets the standard 404 JSON.
- A path that resolves to a file inside the dist folder (after `resolve()`, to block `..` escapes) is served with `FileResponse`.
- Anything else gets `index.html`.

The UI's assets are hashed by Vite, so caching needs no special handling.

*Alternative:* nginx in front. That can come with Docker Compose in milestone 5. This route keeps a single process for now and works unchanged behind nginx later.

### D7. Frontend structure
```
frontend/
  package.json, package-lock.json, tsconfig.json, vite.config.ts, index.html
  src/
    main.tsx, App.tsx            # tiny path router: "/" and "/drafts/:id" (History API)
    api/types.ts                 # hand-written mirrors of the Pydantic models
    api/client.ts                # fetch wrapper; non-2xx -> ApiError {status, body}
    model/backlog.ts             # pure edit ops + nextId + validate()
    model/errors.ts              # ApiError -> plain-language message (413/502/503/...)
    hooks/useDraft.ts            # load, local state, debounced autosave, conflict state
    hooks/useRunPolling.ts       # poll GET /api/jira/runs/{id} every 1s while pending/running
    components/                  # DraftList, StepNav, SpecStep, EpicsStep, TicketsStep
                                 # (EpicCard, TicketCard, SubtaskRow, ListEditor,
                                 #  DependsOnPicker), PlanStep, ResultsStep,
                                 #  OpenQuestions, ProblemList, ErrorNotice, ConflictDialog
    test/setup.ts, test/fakeApi.ts
```

- **No router or state library.** There are two routes, and the state is one draft object updated by `useReducer` with the pure operations from `model/backlog.ts`.
- **Hand-written types.** A code generator would be an extra dependency.
- **Type drift guard:** `api/types.ts` is type-checked against `backend/tests/fixtures/sample_backlog.json`, which is imported in a test file. A field rename in the backend fixture then fails `tsc`.
- **Plain CSS** in one stylesheet.

### D8. IDs and dependency rules in the UI
- **New IDs:**
  - an epic gets `E{n}`, where n is one more than the largest epic number in use
  - a ticket gets `{epic}-T{n}`, where n is one more than the largest `T` number among all IDs with that epic prefix anywhere in the backlog
  - a sub-task gets `{ticket}-S{n}`, counted the same way

  Scanning the whole backlog matters because a moved ticket keeps its ID: E1-T2 can live under E3, and E1 must not reissue `E1-T2`.
- **Moves keep IDs,** so `depends_on` stays valid without rewriting.
- **Deleting a ticket** returns the backlog plus the count of `depends_on` references removed. The UI shows that count.
- **Deleting an epic** deletes its tickets and cleans up their dependencies the same way.
- **Regenerating** an epic's tickets is done by the backend, which renumbers. Any `depends_on` elsewhere that pointed at a replaced ticket is left as is, since the backend keeps unresolved entries. The plan reports it as a skipped link, which the Dry-run step shows.

### D9. Validation mirrors the schema, with the server as backstop
`validate(backlog)` returns `{path, message}` problems for exactly what `Backlog` rejects:
- an empty `project_key`
- an empty or over-120-character summary at any level
- a ticket with no acceptance criteria
- duplicate local IDs, which only arise if JSON is imported

If `/api/jira/plan` still answers 422, the UI lists FastAPI's `loc` and `msg` entries in the same problem list. A mismatch between the two checks degrades to a visible message, never a silent failure.

### D10. Autosave
`useDraft` keeps a local draft and a `dirty` flag:
- **When it saves:** 1 s after the last change, or at once on a step change. It sends `PUT` with `base_revision` and stores the returned revision.
- **One save at a time:** a change made during a save schedules another save after it.
- **On 409:** the hook switches to `conflict` and stops saving. The dialog offers:
  - **Load newer:** replace the local draft with the server's.
  - **Overwrite:** re-send the local draft with the server's revision as its base.
- **Leaving with unsaved edits:** while `dirty` or saving, a `beforeunload` handler warns the TL.

### D11. Frontend tests run against an in-memory fake API
`test/setup.ts` replaces `globalThis.fetch` with a function that throws "network disabled in tests". `fakeApi.ts` installs a router over `fetch` that implements:
- drafts in memory, with revisions and 409s
- canned propose responses taken from the backend fixtures
- plan and run endpoints, including a `partial` run, then resume

A flow test uses it to drive the whole path, and simulates a reload by unmounting and remounting `App` against the same fake. Fake timers cover the debounce and polling.

## Risks / Trade-offs

- **[Hand-written TS types drift from Pydantic]** → The fixture type check in D7 catches changes to the backlog shape. Response models (Plan, RunView) are smaller, and the flow tests use their real JSON shapes.
- **[The background task is lost on shutdown]** → The run stays `running` until restart, when `reset_running()` makes it resumable, and the UI offers Resume. Same guarantee as milestone 3.
- **[A long blocking request is still possible from the CLI or API clients]** → It is unchanged by design, and the UI always uses `background`.
- **[Last-writer conflicts are coarse, per draft]** → Acceptable for a few TLs, each normally working on their own draft. The conflict dialog makes the choice explicit.
- **[A 2 MB cap could reject an unusually large PRD]** → That PRD would also exceed the 32k model context by a wide margin (about 600k tokens). The 413 message states the limit.
- **[npm dependency surface]** → The lockfile is committed, the versions are pinned, and there are only 2 runtime packages.

## Migration Plan

- **Existing databases:** `RunStore` adds the `draft_id` column on start when it is missing. Old runs get `NULL` and are unaffected.
- **Rollback:** the extra column is ignored by milestone 3 code, and the `drafts` table is unused by it. No down-migration is needed.
- **Deployment:** for now, run `npm ci && npm run build` and set `FRONTEND_DIST_DIR=../frontend/dist`, or wherever the build lands relative to the backend working directory. Milestone 5 moves this into Docker Compose.
