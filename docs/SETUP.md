# Setting up and starting Spec-to-Backlog

This guide takes you from a fresh checkout to a running app that tech leads can open in a browser. For what the app does and the full API, see the [README](../README.md). To verify a new installation against the real systems, see [TARGET_ENVIRONMENT_CHECKS.md](TARGET_ENVIRONMENT_CHECKS.md).

**Contents**
1. [What you need](#1-what-you-need)
2. [Get the code](#2-get-the-code)
3. [Configure: `backend/.env`](#3-configure-backendenv)
4. [Start it: choose one way](#4-start-it-choose-one-way)
   - [A. Docker Compose (recommended for the team server)](#a-docker-compose-recommended-for-the-team-server)
   - [B. From source, one process (no Docker)](#b-from-source-one-process-no-docker)
   - [C. Development mode (two processes, live reload)](#c-development-mode-two-processes-live-reload)
5. [First start: set up Settings](#5-first-start-set-up-settings)
6. [Check that it works](#6-check-that-it-works)
7. [Day-to-day operation](#7-day-to-day-operation)
8. [Troubleshooting](#8-troubleshooting)
9. [Security notes](#9-security-notes)

---

## 1. What you need

| Need | Why | Check |
|---|---|---|
| **The vLLM server**, OpenAI-compatible `/v1`, serving Qwen 3.8 27B, with `--max-model-len` ≥ 32768 and `--api-key` set | Proposes the backlog | `curl -H "Authorization: Bearer <key>" http://<vllm-box>:8000/v1/models` |
| **A Jira service account:** Cloud uses an email and an API token, Data Center a personal access token. It needs *Browse Projects*, *Create Issues* and *Link Issues* on the target projects. | Creates the approved backlog | `curl -u <email>:<token> https://<site>.atlassian.net/rest/api/2/myself` (Cloud) |
| **Network access** from the app's machine to both of the above | | |
| One of these runtimes: | | |
| – **Docker** with Compose v2 (way A) | Easiest on a server | `docker compose version` |
| – **Python 3.12** and **Node 20+** (24 recommended) with npm (ways B and C) | Runs from source | `python3.12 --version`, `node --version` |

The app has **no login**. Run it only where your team reaches it over the VPN (see [section 9](#9-security-notes)).

## 2. Get the code

```bash
git clone <repo-url> spec2backlog
cd spec2backlog
```

Every command below runs from this folder (the **repo root**) unless it says `cd backend` or `cd frontend`.

## 3. Configure: `backend/.env`

All configuration comes from one file, `backend/.env`. Environment variables of the same name override it.

```bash
cp .env.example backend/.env
chmod 600 backend/.env          # it will hold tokens
```

Open `backend/.env` and fill in the values below. Every key is explained by a comment in the file. Empty values count as "not set".

### 3.1 The model

| Key | Set it to |
|---|---|
| `LLM_PROVIDER` | `vllm`. Use `fake` only for trying the screens without a model: every proposal then fails with "model unavailable". |
| `VLLM_BASE_URL` | e.g. `http://vllm-box:8000/v1`. It must end in `/v1`. **With Docker, use the vLLM box's host name or IP, never `localhost`.** |
| `VLLM_API_KEY` | The server's `--api-key`. |
| `VLLM_MODEL` | **Exactly** the `id` that `/v1/models` lists. |
| `VLLM_MAX_CONTEXT_TOKENS` | The `max_model_len` that `/v1/models` lists (default 32768, minimum 8192). |

You can leave the rest of the LLM settings at their defaults: `LLM_MAX_CONCURRENCY`, `LLM_TEMPERATURE`, `LLM_MAX_OUTPUT_TOKENS`, `LLM_TIMEOUT_SECONDS` and `VLLM_ENABLE_THINKING`.

### 3.2 Jira

| Key | Cloud | Data Center |
|---|---|---|
| `JIRA_FLAVOR` | `cloud` | `datacenter` |
| `JIRA_BASE_URL` | `https://<site>.atlassian.net` | `https://jira.<your-domain>` |
| `JIRA_DEFAULT_PROJECT` | Optional, e.g. `LM` | Optional |
| Credentials | `JIRA_EMAIL` + `JIRA_API_TOKEN` | `JIRA_PAT` |

Leave `JIRA_FLAVOR` empty to run without Jira. You can still propose and edit backlogs, but not create them.

### 3.3 The Jira mapping: seed values only

`JIRA_ISSUE_TYPE_*`, `JIRA_STORY_POINTS_FIELD`, `JIRA_EPIC_LINK_FIELD`, `JIRA_EPIC_NAME_FIELD` and `JIRA_LINK_TYPE` are used **once**, to create version 1 of the Jira mapping on the very first start. After that, change them in the app under **Settings → Jira mapping**; editing them in `.env` has no effect.

Fill them in now if you know the values. Otherwise do it in Settings after the first start ([section 5](#5-first-start-set-up-settings)). Typical differences from the defaults:
- No Spike issue type: `JIRA_ISSUE_TYPE_SPIKE=Task`.
- Sub-task is called `Subtask`: `JIRA_ISSUE_TYPE_SUBTASK=Subtask`.
- Data Center: `JIRA_EPIC_LINK_FIELD=customfield_…` is required. To find the IDs, run `curl … $JIRA_BASE_URL/rest/api/2/field` and look for "Epic Link", "Epic Name" and "Story Points".

### 3.4 Storage, UI and logging

| Key | Default | Notes |
|---|---|---|
| `DATABASE_PATH` | `data/spec2backlog.db` | The SQLite file for drafts, Jira runs and Settings versions. It is relative to where the backend runs (`backend/`). **Docker ignores it** and uses the `/data` volume. |
| `FRONTEND_DIST_DIR` | empty | Set only in way B (`../frontend/dist`). Docker sets it itself. |
| `SEED_CONTENT_DIR` | empty | Leave empty. Docker sets it itself. |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING` or `ERROR`. |
| `LOG_FORMAT` | `text` | `json` if a log collector reads the logs. |

A wrong value never half-starts the app: startup stops with one message naming every invalid setting, without printing secrets.

---

## 4. Start it: choose one way

| Way | Use it for | Processes | Port |
|---|---|---|---|
| **A. Docker Compose** | The team server | 1 container | 8000 |
| **B. From source, one process** | A server without Docker | 1 Python process | 8000 |
| **C. Development** | Changing the code | backend and Vite | 5173 (UI), 8000 (API) |

### A. Docker Compose (recommended for the team server)

**Start:**
```bash
docker compose up -d --build
```
The first build downloads the base images and npm and pip packages, which takes a few minutes. Later starts take seconds.

**Check:**
```bash
docker compose ps                  # STATUS shows "(healthy)" within about 30 seconds
curl -s localhost:8000/api/health  # {"status":"ok","llm_provider":"vllm","model":"…","jira_flavor":"…"}
```
Then open **http://\<server\>:8000/** in a browser.

**What you get:**
- One container, `spec2backlog`, serving the UI and the API on port 8000. It runs as a non-root user and has a health check.
- The database is in the Docker volume `spec2backlog_s2b-data`, mounted at `/data`. It survives restarts, rebuilds and `docker compose down`.
- It reads `backend/.env`. `docker-compose.yml` sets the image's own paths (`FRONTEND_DIST_DIR`, `SEED_CONTENT_DIR`, `DATABASE_PATH`), so a `.env` copied from `.env.example` works unchanged.

**Options:**
```bash
S2B_PORT=8080 docker compose up -d            # publish another port
S2B_ENV_FILE=/etc/spec2backlog.env docker compose up -d   # use another env file
```

**Stop, start, logs:**
```bash
docker compose logs -f          # follow the logs
docker compose restart          # restart, for example after editing backend/.env
docker compose down             # stop and remove the container; the volume (your data) is kept
docker compose up -d            # start again
```

> `docker compose down -v` **deletes the volume**, which means all drafts, Jira run records and Settings history. Don't use `-v` unless you mean it.

### B. From source, one process (no Docker)

**1. Install the backend** (Python 3.12). These commands use [uv](https://docs.astral.sh/uv/); plain `python3.12 -m venv .venv && .venv/bin/pip install -e .` works too.
```bash
cd backend
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -e .
cd ..
```

**2. Build the UI** (Node 20+):
```bash
cd frontend
npm ci
npm run build                   # writes frontend/dist
cd ..
```

**3. Point the backend at the build.** In `backend/.env`, set:
```
FRONTEND_DIST_DIR=../frontend/dist
```

**4. Start it,** from `backend/`, so that `backend/.env` and `backend/data/` are found:
```bash
cd backend
.venv/bin/uvicorn spec2backlog.main:create_app --factory --host 0.0.0.0 --port 8000
```

Open **http://\<server\>:8000/**. Stop it with Ctrl+C.

**To keep it running,** use your service manager. A minimal systemd unit:
```ini
# /etc/systemd/system/spec2backlog.service
[Unit]
Description=Spec-to-Backlog
After=network-online.target

[Service]
User=spec2backlog
WorkingDirectory=/opt/spec2backlog/backend
ExecStart=/opt/spec2backlog/backend/.venv/bin/uvicorn spec2backlog.main:create_app --factory --host 0.0.0.0 --port 8000
Restart=on-failure

[Install]
WantedBy=multi-user.target
```
```bash
sudo systemctl daemon-reload && sudo systemctl enable --now spec2backlog
journalctl -u spec2backlog -f   # logs
```

### C. Development mode (two processes, live reload)

**1.** Install as in way B step 1, but with the dev extras: `uv pip install --python .venv/bin/python -e ".[dev]"`. Leave `FRONTEND_DIST_DIR` empty.

**2. Terminal 1, the backend** (with `--reload` to pick up Python changes):
```bash
cd backend
.venv/bin/uvicorn spec2backlog.main:create_app --factory --port 8000 --reload
```
To try the screens without a model, start it with `LLM_PROVIDER=fake .venv/bin/uvicorn …` instead: proposals then fail with "model unavailable", and everything else works. To work without Jira, empty `JIRA_FLAVOR` in `backend/.env` (an empty variable on the command line does not override the file).

**3. Terminal 2, the UI:**
```bash
cd frontend
npm ci
npm run dev                     # http://localhost:5173, which forwards /api to :8000
```

**4. Tests:**
```bash
cd backend && .venv/bin/pytest          # network is blocked in tests
cd frontend && npm run check && npm test
```

**5. Browser end-to-end tests** (optional, Playwright). They need the backend virtualenv from step 1.
```bash
cd frontend
npm run e2e:install                     # once: downloads Chromium
npm run e2e                             # builds the UI and runs e2e/*.spec.ts against the real backend
```
The suite starts its own backend on port 4173, with a scripted fake model and a fake Jira on localhost, and never reads `backend/.env`. Your development servers can keep running. Failure traces are written to `frontend/test-results/`.

---

## 5. First start: set up Settings

On the first start against an empty database, the app creates **version 1** of five Settings documents:
- **Breakdown rules**, from `rules/breakdown.md`
- **Epics prompt** and **Tickets prompt**, from `prompts/*.md`
- **Jira mapping**, from the `JIRA_*` seed values
- **Review checks**, from the built-in defaults

After that, tune everything in the browser. Open **Settings** in the header.

1. **Jira mapping:** check every value against your Jira project:
   - the six issue type names, case-sensitive (Spike → `Task` if you have no Spike type)
   - the story points field, if you want points written
   - on Data Center, the Epic Link and Epic Name fields
   - the link type, usually `Blocks`

   Fill **Your name** and click **Save as version N**.
2. **Breakdown rules:** adjust them to your team's conventions (story size, Task vs Spike, and so on), and save.
3. **Review checks:** set the maximum tickets per epic and the near-duplicate threshold. These only drive warnings; they never block anything.
4. **Leave the prompts alone** until you have tried a few PRDs. If a change makes proposals worse, open the tab's **History** and click **Restore** on an older version.

Every save is a new version. The **History** on each tab shows who changed what and when, and offers diffs.

## 6. Check that it works

**Quick checks:**
```bash
curl -s localhost:8000/api/health            # model and Jira flavor are what you configured
curl -s localhost:8000/api/jira/projects     # lists your projects: the credentials work
curl -s localhost:8000/api/settings          # five documents, version 1 by "seed" or later
```

**A real run,** with a Jira **test** project, never a team's working project:
1. In the browser, click **New draft**, paste a PRD, choose the test project, and click **Propose epics**.
2. Review the epics, then **Generate tickets**, edit them, and click **Continue to dry-run**. The dry-run shows the exact Jira requests, and nothing has been written yet.
3. Click **Create N issues in TEST** and confirm. The Results step shows progress and a Jira link for every issue.
4. In Jira, search `labels = s2b-…` (the run label shown on Results) to see the whole batch.

For a complete acceptance pass, including link direction, resume after failures and the Docker deployment, follow [TARGET_ENVIRONMENT_CHECKS.md](TARGET_ENVIRONMENT_CHECKS.md).

## 7. Day-to-day operation

**Update to a new version of the code:**
```bash
git pull
docker compose up -d --build                           # way A
# way B: reinstall the backend (step 1), rebuild the UI (step 2), restart the service
```
Database changes apply automatically on start: new tables and columns are added in place, and existing data is kept.

**Back up the data.** It's one SQLite file holding drafts, Jira run records (which map each item to its Jira key, needed to resume runs) and all Settings versions.
```bash
# way A: archive the volume (the container can keep running)
docker run --rm -v spec2backlog_s2b-data:/data -v "$PWD":/backup alpine tar czf /backup/s2b-data-$(date +%F).tgz -C /data .
# way B: copy backend/data/ (stop the service first, or use: sqlite3 spec2backlog.db ".backup copy.db")
```

**Restore (way A):**
```bash
docker compose down
docker run --rm -v spec2backlog_s2b-data:/data -v "$PWD":/backup alpine sh -c "rm -rf /data/* && tar xzf /backup/s2b-data-<date>.tgz -C /data"
docker compose up -d
```

**Logs:** `docker compose logs -f` (A), or `journalctl -u spec2backlog -f` (B).
- Every API request has a request ID. A "Reference: …" shown in the UI is that ID: search the logs for it.
- Logs never contain PRD text, prompts, ticket content or secrets.

**Changing `.env`:** restart afterwards (`docker compose restart`, or restart the service). Jira mapping changes belong in **Settings** and need no restart.

## 8. Troubleshooting

| Symptom | Cause and fix |
|---|---|
| The app won't start: "Invalid configuration: …" | The message names every bad setting. Fix them in `backend/.env` and start again. |
| The app won't start: "Missing prompt file …" | The seed files aren't where expected. From source, start from `backend/`. In Docker, rebuild the image. |
| `docker compose ps` stays "unhealthy" or restarts | Run `docker compose logs`. Usually a configuration error, see the previous rows. |
| The header says "Jira: not configured", or creating is disabled | `JIRA_FLAVOR` is empty, or credentials are missing. The 503 message names the missing settings. |
| "The model server is unavailable." | `VLLM_BASE_URL` is unreachable from where the app runs. In Docker, `localhost` means the container itself, so use the vLLM box's name or IP. Check proxies and the firewall. |
| "The PRD is too large for the model's context window." | Shorten the PRD or split it into separate drafts. Check that `VLLM_MAX_CONTEXT_TOKENS` matches the server. |
| "The model returned an answer that does not match the backlog format" | Retry, or add extra instructions. If it happens often, see "vLLM server requirements" in the README (structured output backend). |
| Run stops at preflight: 'no issue type "Spike"' | Settings → Jira mapping → set Spike to an existing type (e.g. `Task`), save, then **Resume**. |
| Run stops part-way with a Jira field error | Fix the field in Settings → Jira mapping, then on Results click **Resume with current mapping (vN)**. Plain **Resume** keeps the mapping the run started with. |
| Startup log: "JIRA_… differs from the active Jira mapping" | Expected after you changed the mapping in Settings. The `.env` value only seeds version 1. Update `.env` to match if you want, to silence it. |
| "Cannot reach the backend." banner in the UI | The backend is down or restarting. Check `docker compose ps` or the service status, then click **Retry**. |
| Port 8000 already in use | `S2B_PORT=8080 docker compose up -d` (A), or `--port 8080` (B). |
| A "Reference: …" on an error | Search the logs for that ID. The full error is logged there, never shown in the UI. |

## 9. Security notes

- **No login:** the app is meant for a few tech leads and architects on the VPN. Anyone who can open it can create issues with the service account and change Settings. Don't expose it to the internet. If you put it behind a reverse proxy, let the proxy handle TLS and access control.
- **Secrets** live only in `backend/.env`, which is git-ignored and `chmod 600`. They are never shown in the UI, in error messages or in logs.
- **PRD text** goes only to your own vLLM server and the local database. Only the approved tickets go to Jira.
- **Use a dedicated service account** with access to the needed projects only.
