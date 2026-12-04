# Target-environment checks

These checks run **only on a machine that can reach the real vLLM server and a real Jira**. The development machine cannot reach either, so everything here was verified there only against fakes and mocked HTTP. This runbook is the hand-off to the session that runs on the target machine.

- **Who runs it:** a person or a Claude Code session on the target machine, with this repo checked out.
- **Status of each check:** `NOT RUN` until someone fills in the [results table](#results).
- **Covers:**
  - M2 (vLLM), from `openspec/changes/archive/2026-12-01-add-backlog-proposal`
  - M3 (Jira), from `openspec/changes/archive/2026-12-01-add-jira-creation`
  - M4a (UI), from `openspec/changes/archive/2026-12-01-add-review-ui`
  - M4b (Settings), from `openspec/changes/archive/2026-12-02-add-settings-versioning`: the J-check mapping steps, the U3 resume choice, and U5
  - M5 (hardening), from `openspec/changes/archive/2026-12-04-add-hardening`: review warnings (U6) and deployment with Docker Compose (D1)

## Rules for whoever runs this

1. **Run the sections in order: P → V → J → U → D.** Inside a section, run the checks in order. If a check fails, stop that section and record the failure. Later sections may still run only if they don't depend on it (the dependencies are listed per check).
2. **Use a dedicated Jira test project only.** It is called `TEST` below, so substitute its real key everywhere. Our project keys are two letters and issue keys are that prefix plus a sequential number (for example `LM-8888`), so expect keys like `<KEY>-1234` in every result. The tool never builds keys itself: it records whatever key Jira returns. Never point these checks at a team's working project. Every issue created here carries a run label `s2b-…`, so it can be found and removed (check J9).
3. **Never change code to make a check pass.** Most failures are fixed by a setting. The "On failure" line of each check names which one. If a check needs a code change, record the exact error and evidence, and stop. The fix goes through OpenSpec on the development side.
4. **Never paste secrets into evidence, screenshots, issues or commits.** Tokens live only in `backend/.env`. Before saving a screenshot, check that no token, password or personal data is visible.
5. **Restart the backend after every `.env` change.** Settings are read once at startup.
6. **The Jira mapping lives in Settings, not `.env`.** The `JIRA_ISSUE_TYPE_*`, `JIRA_*_FIELD` and `JIRA_LINK_TYPE` variables only create version 1 on the first start. After that, change the mapping with the `set_mapping` helper (see "J. Shared setup") or the Settings page. A mapping change needs **no restart**: it applies to the next dry-run or run. If the startup log warns that a `JIRA_*` variable "differs from the active Jira mapping", that is expected after such a change.
7. **Record every check** in the [results table](#results): result `PASS`, `FAIL` or `BLOCKED`, the date, who ran it, and the evidence file names. A check counts as `PASS` only when **every** item in its "Pass when" list holds.

## Evidence

Everything a check saves goes to one folder per session. It is git-ignored because it can contain internal Jira data. Share it deliberately if needed.

```bash
cd backend
export EVID=../docs/target-env-evidence/$(date +%F)
mkdir -p "$EVID"
```

**File naming:**
- Screenshots: `<check-id>-<nn>-<what>.png`, for example `J5-02-epic-tree.png` or `U2-04-tickets-step.png`.
- Saved responses and logs: `<check-id>-<what>.json` or `.txt`.

The "Evidence" line of each check names exactly which files it needs.

---

## P. Preparation

### P1. Install and configure

**Depends on:** nothing.

**Steps:**
```bash
git pull                                   # the commit under test
git rev-parse --short HEAD > "$EVID/P1-commit.txt"
cd backend
uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/pytest -q | tail -3 > "$EVID/P1-pytest.txt"
cp ../.env.example .env                    # only if backend/.env does not exist yet
```

**Edit `backend/.env`:**
- Set `LLM_PROVIDER=vllm`, `VLLM_BASE_URL` and `VLLM_API_KEY`. Leave `VLLM_MODEL` for check V1.
- Fill in the Jira settings for the test instance:
  - `JIRA_FLAVOR` and `JIRA_BASE_URL`
  - `JIRA_DEFAULT_PROJECT=TEST`
  - credentials: `JIRA_EMAIL` + `JIRA_API_TOKEN` for Cloud, or `JIRA_PAT` for Data Center
- Leave the `JIRA_*_FIELD` values empty for now. Checks J2 and J3 fill them in.

**Pass when:**
- `P1-pytest.txt` shows every test passing and 0 failed.
- `backend/.env` exists and is **not** listed by `git status`.

**Evidence:** `P1-commit.txt`, `P1-pytest.txt`.

---

## V. vLLM (milestone 2)

### V1. Model name and context window

**Depends on:** P1.

**Steps:**
```bash
source <(grep -E '^(VLLM_BASE_URL|VLLM_API_KEY)=' .env | sed 's/^/export /')
curl -sS -H "Authorization: Bearer $VLLM_API_KEY" "$VLLM_BASE_URL/models" | python3 -m json.tool > "$EVID/V1-models.json"
grep -E '"id"|"max_model_len"' "$EVID/V1-models.json"
```

**Then:**
- Set `VLLM_MODEL` in `.env` to the `id` shown, **exactly**.
- Set `VLLM_MAX_CONTEXT_TOKENS` to the `max_model_len` shown.

**Pass when:**
- The call returns 200 and lists one Qwen 3.8 27B model.
- `max_model_len` ≥ 32768.

**On failure:**
- 401 means `VLLM_API_KEY` is wrong.
- A connection error means `VLLM_BASE_URL` or the network is wrong. The URL must end in `/v1`.
- If `max_model_len` < 32768, record the value. The server must be started with `--max-model-len 32768` or more, and the tool rejects values below 8192.

**Evidence:** `V1-models.json`.

### V2. Health with the real provider

**Depends on:** V1.

**Steps:**
```bash
.venv/bin/uvicorn spec2backlog.main:create_app --factory --port 8000 > "$EVID/V2-server.log" 2>&1 &
sleep 3; curl -sS http://localhost:8000/api/health | tee "$EVID/V2-health.json"
```

**Pass when:**
- The server starts.
- The health response is `{"status":"ok","llm_provider":"vllm","model":"<V1 id>","jira_flavor":"<cloud|datacenter>"}`.
- No secret value appears in the response or in `V2-server.log`.

**On failure:** a startup error names the invalid setting. Fix it in `.env` and restart.

**Evidence:** `V2-health.json`, `V2-server.log`.

### V3. Real two-pass proposal: structured output and thinking off

**Depends on:** V1.

This check confirms that vLLM accepts `response_format: json_schema` with `strict: true` and `chat_template_kwargs.enable_thinking=false`, and that the model's answers pass validation.

**Steps:**
```bash
time .venv/bin/python -m spec2backlog.cli propose tests/fixtures/sample_prd.md --project TEST \
  > "$EVID/V3-backlog.json" 2> "$EVID/V3-stderr.txt"; echo "exit=$?" | tee -a "$EVID/V3-stderr.txt"
python3 -c 'import json;b=json.load(open("'"$EVID"'/V3-backlog.json"));e=b["epics"];t=[x for p in e for x in p["tickets"]];print(len(e),"epics",len(t),"tickets",sum(len(x["subtasks"]) for x in t),"subtasks",len(b["open_questions"]),"questions")' | tee "$EVID/V3-counts.txt"
grep -c "<think>" "$EVID/V3-backlog.json"   # expect 0
```

**Pass when:**
- The exit code is `0`.
- `V3-backlog.json` is valid JSON with 2–8 epics, every epic has at least 1 ticket, and there is at least 1 open question. The sample PRD deliberately leaves gaps.
- There is no `<think>` text anywhere.
- `V3-stderr.txt` mentions no retry. If there is a retry but the exit code is still 0, record PASS with the note "retry seen", plus the retry's validation errors.
- The time is recorded in the results notes.

**On failure:**
- **Exit 3:** some epics failed. Keep `V3-stderr.txt`. It names each failed epic and its validation errors.
- **HTTP 400 mentioning `json_schema`, a guided-decoding backend or an unsupported schema keyword:** vLLM's structured-output backend rejects a keyword. Record the message, then restart vLLM with another backend: `--guided-decoding-backend`, or `--structured-outputs-config` on newer vLLM. See README, "vLLM server requirements".
- **400 mentioning `chat_template_kwargs` or `enable_thinking`:** record it. This needs a code decision, so do not work around it.
- **Exit 1 with "timed out":** raise `LLM_TIMEOUT_SECONDS` and record both the old and new values.

**Evidence:** `V3-backlog.json`, `V3-stderr.txt`, `V3-counts.txt`.

### V4. Context-window guard on a real-size input

**Depends on:** V1.

**Steps:**
```bash
for i in $(seq 1 60); do cat tests/fixtures/sample_prd.md; done > "$EVID/V4-huge-prd.md"
.venv/bin/python -m spec2backlog.cli propose "$EVID/V4-huge-prd.md" --project TEST > /dev/null 2> "$EVID/V4-stderr.txt"; echo "exit=$?" | tee -a "$EVID/V4-stderr.txt"
```

**Pass when:**
- The exit code is `1`.
- The error says the prompt exceeds the context window and gives the estimate and the limit.
- The vLLM server received **no** request for this run. Check the vLLM access log if available; otherwise record "not checked".

**Evidence:** `V4-stderr.txt`.

---

## J. Jira (milestone 3)

**Shared setup: the `set_mapping` helper.** Define it once in the shell you use for the J checks. It reads the active Jira mapping, changes the given values, and saves a new version as author "target-env check". Values are `path=value`: `issue_types.Spike=Task`, `story_points_field=customfield_10016` (empty to clear), `epic_link_field=…`, `epic_name_field=…`, `link_type=Blocks`, `default_labels=a,b`. It prints the new version number, or the backend's problems if the save is refused.

```bash
set_mapping() {
  python3 - "$@" <<'PY'
import json, sys, urllib.request, urllib.error
url = "http://localhost:8000/api/settings/jira_mapping"
active = json.load(urllib.request.urlopen(url))
content = active["content"]
for arg in sys.argv[1:]:
    path, value = arg.split("=", 1)
    if path == "default_labels":
        value = [v.strip() for v in value.split(",") if v.strip()]
    target, *rest = path.split(".")
    if rest:
        content[target][rest[0]] = value
    else:
        content[target] = value
body = {"base_version": active["version"], "author": "target-env check", "note": " ".join(sys.argv[1:]), "content": content}
request = urllib.request.Request(url, data=json.dumps(body).encode(), method="PUT", headers={"Content-Type": "application/json"})
try:
    print("mapping version", json.load(urllib.request.urlopen(request))["version"])
except urllib.error.HTTPError as error:
    print("REFUSED", error.code, error.read().decode())
PY
}
curl -sS http://localhost:8000/api/settings/jira_mapping | python3 -m json.tool > "$EVID/J-mapping-v1.json"   # the seeded version
```

**Shared setup** for J4 onwards: a copy of the synthetic test backlog aimed at the test project. It has 3 epics, 6 tickets (Story, Task, Spike), 2 sub-tasks and 5 dependencies, one of which crosses epics.

```bash
python3 -c 'import json;b=json.load(open("tests/fixtures/sample_backlog.json"));b["project_key"]="TEST";json.dump({"backlog":b},open("'"$EVID"'/J-request.json","w"))'
```

**Expected plan order** (step number → item): 1–3 epics E1, E2, E3 · 4–9 tickets E1-T1, E1-T2, E2-T1, E2-T2, E3-T1, E3-T2 · 10–11 sub-tasks E1-T1-S1, E1-T1-S2 · 12–16 links.

The links, as "blocker **blocks** dependent":

| Blocker | Dependent |
|---|---|
| E3-T1 | E1-T1 |
| E1-T1 | E1-T2 |
| E2-T1 | E2-T2 |
| E1-T1 | E2-T2 |
| E3-T1 | E3-T2 |

### J1. Authentication and project list

**Depends on:** P1. The backend is running, as in V2. It can also run with `LLM_PROVIDER=fake` if section V is blocked.

**Steps:**
```bash
curl -sS http://localhost:8000/api/jira/projects | python3 -m json.tool > "$EVID/J1-projects.json"; grep -n '"TEST"' "$EVID/J1-projects.json"
```

**Pass when:** the response is 200 and lists `TEST`.

**On failure:**
- 503 names the missing settings.
- 502 with 401/403 means the credentials or the service account's *Browse Projects* permission are wrong.
- If `TEST` is missing from the list, the account cannot see the project.

**Evidence:** `J1-projects.json`.

### J2. Issue type names

**Depends on:** J1.

**Steps:** run the curl for your flavor. The credentials are read from `.env` only into the shell.
```bash
source <(grep -E '^(JIRA_BASE_URL|JIRA_EMAIL|JIRA_API_TOKEN|JIRA_PAT)=' .env | sed 's/^/export /')
# Cloud:
curl -sS -u "$JIRA_EMAIL:$JIRA_API_TOKEN" "$JIRA_BASE_URL/rest/api/2/project/TEST" | python3 -c 'import json,sys;print([t["name"] for t in json.load(sys.stdin)["issueTypes"]])' | tee "$EVID/J2-issue-types.txt"
# Data Center:
curl -sS -H "Authorization: Bearer $JIRA_PAT" "$JIRA_BASE_URL/rest/api/2/project/TEST" | python3 -c 'import json,sys;print([t["name"] for t in json.load(sys.stdin)["issueTypes"]])' | tee "$EVID/J2-issue-types.txt"
```

**Then:** compare the list with the mapping's `issue_types` in `J-mapping-v1.json`, and set every name that differs to the project's exact name, which is case-sensitive. Common differences:
- Sub-task may be called `Subtask`: `set_mapping 'issue_types.Sub-task=Subtask'`
- There may be no Spike type: `set_mapping 'issue_types.Spike=Task'`

Several values can go in one call. No restart is needed. Then save the result:
```bash
curl -sS http://localhost:8000/api/settings/jira_mapping | python3 -m json.tool > "$EVID/J2-mapping.json"
```

**Pass when:** every value under `issue_types` in `J2-mapping.json` appears in `J2-issue-types.txt`. Record the final names and the mapping version in the results notes. Also copy them into `.env` (`JIRA_ISSUE_TYPE_*`), so a fresh database would seed the same values.

**Evidence:** `J2-issue-types.txt`, `J2-mapping.json`.

### J3. Custom field IDs

**Depends on:** J1.

**Steps:**
```bash
# Cloud: -u "$JIRA_EMAIL:$JIRA_API_TOKEN"   Data Center: -H "Authorization: Bearer $JIRA_PAT"
curl -sS <auth> "$JIRA_BASE_URL/rest/api/2/field" | python3 -c 'import json,sys;[print(f["id"],"|",f["name"]) for f in json.load(sys.stdin) if any(k in f["name"].lower() for k in ("epic","story point"))]' | tee "$EVID/J3-fields.txt"
```

**Then set them in the mapping** with `set_mapping`, for example `set_mapping epic_link_field=customfield_10014 epic_name_field=customfield_10011`:
- **Data Center:**
  - `epic_link_field`: the ID of "Epic Link". Required.
  - `epic_name_field`: the ID of "Epic Name". Required if the project's epic create screen requires Epic Name.
- **Both flavors:** `story_points_field` is the ID of "Story Points" or "Story point estimate", **only if** points should be written to Jira. Leave it empty otherwise.

A malformed ID is refused (the helper prints `REFUSED 422` and the problem). No restart is needed. Then save the result:
```bash
curl -sS http://localhost:8000/api/settings/jira_mapping | python3 -m json.tool > "$EVID/J3-mapping.json"
```

**Pass when:** every field the team decided to use has its ID in `J3-mapping.json`, and that ID is listed in `J3-fields.txt`. Record the IDs and the mapping version in the results notes. Also copy them into `.env` (`JIRA_*_FIELD`) for future seeding.

**Evidence:** `J3-fields.txt`, `J3-mapping.json`.

### J4. Dry-run plan

**Depends on:** J2, J3.

**Steps:**
```bash
curl -sS -X POST http://localhost:8000/api/jira/plan -H 'Content-Type: application/json' -d @"$EVID/J-request.json" | python3 -m json.tool > "$EVID/J4-plan.json"
python3 -c 'import json;p=json.load(open("'"$EVID"'/J4-plan.json"));print(len(p["steps"]),"steps",[s["kind"] for s in p["steps"]],p["issue_types"],p["skipped_links"])'
```

**Pass when:**
- There are 16 steps in the order given under "Expected plan order".
- `issue_types` lists exactly the J2 names that are used.
- `mapping_version` equals the version in `J3-mapping.json`.
- `skipped_links` is empty.
- No Jira request was made. The dry-run is offline: nothing new appears in project `TEST`.

**Evidence:** `J4-plan.json`.

### J5. Full create run

**Depends on:** J4.

**Steps:**
```bash
curl -sS -X POST http://localhost:8000/api/jira/runs -H 'Content-Type: application/json' -d @"$EVID/J-request.json" | python3 -m json.tool > "$EVID/J5-run.json"
python3 -c 'import json;r=json.load(open("'"$EVID"'/J5-run.json"));print(r["status"],r["label"],r["counts"]);[print(i["ordinal"],i["local_id"],i["state"],i["key"],i["url"]) for i in r["items"]]' | tee "$EVID/J5-items.txt"
```

**Then, in Jira**, search with the JQL `project = TEST AND labels = <label from J5-run.json> ORDER BY key ASC` and check:
- **Count:** exactly **11** issues: 3 epics, 6 tickets, 2 sub-tasks.
- **Types:**
  - E2-T1 has the Spike mapping, or Task if mapped that way.
  - E3-T1 is a Task.
  - The other tickets are Stories.
  - The sub-tasks have the sub-task type.
- **Parents:**
  - Every ticket belongs to its epic: E1-T1 and E1-T2 → E1, and so on. On Cloud this is the *Parent* field; on Data Center it is *Epic Link*.
  - Both sub-tasks are under the E1-T1 issue.
- **Descriptions** render as formatting, not raw markup:
  - epics: the headings "Goal", "In scope", "Out of scope", "Acceptance criteria"
  - tickets: an "Acceptance criteria" bullet list
  - every description ends with the line "Created by Spec-to-Backlog (run s2b-…)"

  **Cloud:** check this one closely, because REST v2 wiki markup is converted to Cloud's format.
- **Labels:** every issue has the run label. Tickets also keep their own labels from the backlog.
- **Story points** are set on the tickets that have them only if the mapping's `story_points_field` is set; otherwise they are empty. E2-T2 has no estimate in any case.
- **Data Center:** each epic's Epic Name equals its summary, if the mapping's `epic_name_field` is set.

**Pass when:**
- `status` is `completed` and `counts` shows 16 `created`.
- Every item has a key and a URL that opens the issue.
- Everything in the Jira list above holds.

**Evidence:**
- `J5-run.json`, `J5-items.txt`
- `J5-01-jql-result.png`: the JQL search showing all 11 issues with type and parent columns visible
- `J5-02-epic.png`: the E1 epic with its child issues
- `J5-03-ticket.png`: the E1-T1 ticket with description, labels, sub-tasks and links
- `J5-04-subtask.png`: one sub-task with its parent

### J6. Link direction (critical)

**Depends on:** J5.

The code sends a link body with `inwardIssue` = the blocker and `outwardIssue` = the dependent, and expects Jira to show "**blocker blocks dependent**". This has never been checked against a real Jira.

**Steps:**
1. Open the issue created for **E3-T1** ("Create receipt storage with 7-year retention").
2. Open the issue created for **E1-T1** ("Capture a receipt photo with the camera").

**Pass when:**
- On E3-T1, the Issue Links section shows **"blocks"** listing E1-T1 and E3-T2.
- On E1-T1, it shows **"is blocked by"** E3-T1, and **"blocks"** E1-T2 and E2-T2.
- All 5 links in the "Expected plan order" table appear in that direction, with no duplicates.

**On failure:**
- **Directions reversed** (E3-T1 shows "is blocked by" E1-T1): record it with screenshots and **stop**. This needs a one-line code fix in `backend/src/spec2backlog/jira/plan.py` (`dependency_link_body`) plus the test changes, made through OpenSpec on the development side. Do not swap it here.
- **Link type missing or named differently:** `set_mapping link_type=<the project's name for it>`, then run J5 again with a new run (it gets a new label).

**Evidence:** `J6-01-blocker-E3-T1.png`, `J6-02-dependent-E1-T1.png`.

### J7. Preflight failure creates nothing, then fix the mapping and resume

**Depends on:** J4.

**Steps:**
1. Break the mapping: `set_mapping 'issue_types.Spike=NoSuchType'`. No restart.
2. Start a run, and note its `id`:
   ```bash
   curl -sS -X POST http://localhost:8000/api/jira/runs -H 'Content-Type: application/json' -d @"$EVID/J-request.json" | python3 -m json.tool > "$EVID/J7-run.json"
   ```
3. Put back the J2 value (for example `set_mapping 'issue_types.Spike=Spike'`, or `=Task` if J2 mapped it so), then resume with a plain resume:
   ```bash
   curl -sS -X POST http://localhost:8000/api/jira/runs/<id>/resume | python3 -m json.tool > "$EVID/J7-resume.json"
   ```

**Pass when:**
- `J7-run.json` has status `failed_preflight`, and its error names `"NoSuchType"` and "Settings → Jira mapping → Spike".
- JQL for that run's label returns **0** issues before the resume.
- After the resume: status `completed`, `mapping_versions` lists the broken version and then the fixed one (a run that created nothing always takes the current mapping), and JQL for that label returns exactly 11 issues.

**Evidence:** `J7-run.json`, `J7-resume.json`, `J7-01-jql-after-resume.png`.

### J8. Real mid-run failure, the pinned mapping, and resume without duplicates (acceptance criterion 5)

**Depends on:** J5.

A run keeps the Jira mapping it started with. Fixing the mapping only applies to a half-finished run when the resume asks for it (`use_current_mapping`). This check proves both on a real Jira.

**Steps:**
1. `set_mapping story_points_field=customfield_99999`, a field that does not exist. Jira will reject the first ticket that has points (E1-T1, step 4) after the 3 epics are created.
2. Start a run and save it to `J8-run.json` (same curl as J5). Note its `id`.
3. Fix the mapping: `set_mapping story_points_field=<the J3 value, or empty>`.
4. Resume **without** the opt-in, saving to `J8-resume-pinned.json`:
   ```bash
   curl -sS -X POST http://localhost:8000/api/jira/runs/<id>/resume | python3 -m json.tool > "$EVID/J8-resume-pinned.json"
   ```
5. Resume **with** the current mapping, saving to `J8-resume.json`:
   ```bash
   curl -sS -X POST http://localhost:8000/api/jira/runs/<id>/resume -H 'Content-Type: application/json' \
     -d '{"use_current_mapping": true}' | python3 -m json.tool > "$EVID/J8-resume.json"
   ```

**Pass when:**
- `J8-run.json`:
  - status `partial`
  - items 1–3 `created` with keys
  - item 4 (E1-T1) `failed`, with Jira's error naming `customfield_99999`
  - every later item `planned`
- `J8-resume-pinned.json`: still `partial` with the same `customfield_99999` error, `mapping_version` unchanged, and `active_mapping_version` higher.
- `J8-resume.json`:
  - status `completed`
  - `mapping_versions` lists the broken version, then the fixed one
  - the epic keys are **the same** as in `J8-run.json`
- JQL for this run's label returns exactly **11** issues. No summary appears twice, and each epic exists once.
- The 5 links exist once each (spot-check E1-T1 as in J6).

**Evidence:** `J8-run.json`, `J8-resume-pinned.json`, `J8-resume.json`, `J8-01-jql.png`.

### J9. Cleanup

**Depends on:** nothing. Run it last, after the screenshots are taken.

The tool is create-only, so remove the test issues in Jira itself:
1. Search with JQL `project = TEST AND labels in (<every s2b- label from J5, J7, J8, U checks>)`.
2. Use bulk change → Delete. The account needs *Delete Issues*.
3. Delete sub-tasks before their parents if Jira asks.

**Pass when:** the JQL returns 0 issues. Record the labels removed.

**Evidence:** `J9-labels.txt`, listing the labels deleted.

---

## U. Review UI (milestone 4a)

Run this section only after `add-review-ui` is implemented and archived (or at least applied) at the commit under test. Use a desktop browser (Chrome or Firefox, current version) at a window width of at least 1280 px, with the developer console open.

### U1. Build, serve and load

**Depends on:** P1. Section V and J are needed only for U2 onwards.

**Steps:**
```bash
pkill -f "uvicorn spec2backlog" || true     # stop the V2 server: port 8000 must be free
cd ../frontend && npm ci && npm run check && npm test 2>&1 | tail -5 > "$EVID/U1-frontend-tests.txt" && npm run build
cd ../backend && FRONTEND_DIST_DIR=../frontend/dist .venv/bin/uvicorn spec2backlog.main:create_app --factory --port 8000
```
Then open `http://localhost:8000/`, then `http://localhost:8000/drafts/does-not-exist`.

**Pass when:**
- `npm run check` passes and `U1-frontend-tests.txt` shows every test passing.
- The start screen loads: the heading **Drafts**, a **New draft** button, and the header line "Model: … · Jira: …" naming the V1 model and the flavor. **No errors in the console.**
- The unknown-draft URL shows "This draft does not exist (it may have been deleted)." with a **Back to drafts** link, not a blank page or raw error.
- Pressing F5 on that URL serves the app again, not a 404 page.

**Evidence:** `U1-frontend-tests.txt`, `U1-01-start.png` (with the console visible), `U1-02-unknown-draft.png`.

### U2. Full flow with the real model and the test Jira (acceptance criteria 1–4 in the browser)

**Depends on:** U1, V3, J5. J6 must PASS, or the link check below is marked FAIL as well.

**What the UI looks like:** a step bar "1. Spec · 2. Epics · 3. Tickets · 4. Dry-run · 5. Results" (the current step is highlighted; steps not yet reachable are greyed out), and a save indicator next to the draft title that reads **Saved**, **Unsaved changes** or **Saving…**. Confirmations are browser dialogs.

**Steps.** Take each screenshot right after its step.

1. **New draft.** Click **New draft**. Paste the full text of `backend/tests/fixtures/sample_prd.md` into **PRD (markdown or plain text)**. In **Jira project**, choose `TEST`. In **Extra instructions (optional)**, type `mobile only`.
   → `U2-01-spec.png`
2. **Propose epics.** Click **Propose epics** (it reads "Proposing epics…" while the model works). Check:
   - the heading **2. Review the epics** and 2–8 epic cards, each labelled with its ID (E1, E2, …)
   - the box **Open questions (N)** with N ≥ 1

   → `U2-02-epics.png`
3. **Edit epics:**
   - change the **Summary** of E1
   - on the last epic, click **Delete**
   - on E2, add one line to **Acceptance criteria** (one criterion per line)

   → `U2-03-epics-edited.png`
4. **Generate tickets.** Click **Generate tickets (N epics)**. Check:
   - the heading **3. Review the tickets**
   - the deleted epic is not there, and E1 shows your new summary
   - every remaining epic has tickets, or shows "Ticket generation failed for E…" with a **Retry E…** button. If so, click it once and record that in the notes.
   - the **Open questions (N)** box is still shown

   → `U2-04-tickets.png`
5. **Edit tickets:**
   - change one ticket's **Summary**
   - on a ticket, click **Add sub-task to E…-T…**, then fill its **Summary**
   - on another ticket, use **Move to** → choose a different epic. The ticket appears last under that epic with the same ID.
   - on a ticket, open **Depends on (n)** and tick a ticket from another epic

   → `U2-05-tickets-edited.png`
6. **Blocking error:** clear one ticket's **Summary**. Check:
   - the field is outlined in red
   - **Continue to dry-run** and **4. Dry-run** are disabled
   - the box "Fix these before the dry-run:" lists "Ticket E…-T… has an empty summary", and clicking that line puts the cursor in the field

   Type the summary back.
   → `U2-06-blocked.png`
7. **Reload.** Wait until the indicator reads **Saved**, then press F5. Check the same draft opens on **3. Review the tickets** with every edit from steps 3–5 kept (acceptance criterion 2).
   → `U2-07-after-reload.png`
8. **Dry-run.** Click **Continue to dry-run**. Check the heading **4. Dry-run**, and that:
   - the Epics / Tickets / Sub-tasks / Links counts match the tree
   - **Jira issue types needed** uses only the J2 names
   - there is no "Dependencies that will be skipped" box, unless one was created on purpose

   Click one request line to expand its JSON body.
   → `U2-08-plan.png`
9. **Create.** Click **Create N issues in TEST**. The confirmation reads "Create N issues and M links in Jira project TEST? …" with the same N. Accept it.
   → `U2-09-confirm.png`
10. **Results.** Check the heading **5. Results**, then:
    - while it runs: "Creating issues in Jira…" with "Created x of y items" and a progress bar
    - at the end: "Completed: every item was created."
    - every issue row has a Jira key link, and the run label `s2b-…` is shown

    Click 3 links, including one sub-task. Each must open the right issue.
    → `U2-10-results.png`
11. **In Jira**, search with JQL `labels = <the run label>`. Check the count, the parents, the moved ticket under its new epic, the added sub-task, and the cross-epic dependency in "blocks" direction.
    → `U2-11-jira.png`

**Pass when:** every check in steps 2–11 holds, and the console shows no errors throughout. Record any warning in the notes. Record the total time from step 1 to step 10, since the success target is under 15 minutes for a typical PRD.

**Evidence:** `U2-01` … `U2-11` screenshots, plus the run label.

### U3. Reload during creation and resume in the UI

**Depends on:** U2.

**Steps:**
1. On the U2 draft's Results step, check that steps 1–4 in the step bar are greyed out (the draft is locked). Click **Copy into a new draft**. The copy, titled "Copy of …", opens on **3. Review the tickets**.
2. Click **Settings** in the header, open the **Jira mapping** tab, set **Story points field** to `customfield_99999`, fill **Your name**, and click **Save as version N**. No restart is needed. Note the version number in the "Saved as version N" message. Go back to the copied draft (browser Back, or **Spec-to-Backlog** → the draft).
3. Click **Continue to dry-run**, then **Create N issues in TEST**, and accept. As soon as the Results step shows, **press F5**.
   → `U3-01-progress-after-reload.png`

   If the run ended before the reload, still reload, and write "finished before reload" in the notes. The check then only shows that the same run is shown again.
4. When it ends, check the status reads "Stopped before the end. …" and the failed item shows Jira's error naming `customfield_99999`.
   → `U3-02-partial.png`
5. In **Settings → Jira mapping**, set **Story points field** back to the J3 value (or empty) and click **Save as version N**. Return to the draft's Results step and reload it. Check that it now shows both **Resume** and **Resume with current mapping (vN)**, where N is the version you just saved, and that the line "Jira mapping: v… " lists the version the run used.
   → `U3-03-resume-choices.png`
6. Click **Resume with current mapping (vN)**.
   → `U3-04-completed.png`

**Pass when:**
- After the reload, **5. Results** reopens and shows the same run label as before the reload.
- The `partial` run shows the error and offers **Resume**. After the mapping fix it also offers **Resume with current mapping (vN)**.
- After that resume, the status is "Completed: every item was created.", the run lists both mapping versions, and JQL for this run's label returns no duplicate summaries.
- Steps 1–4 stay greyed out while the draft has a run.

**Evidence:** `U3-01` … `U3-04`.

### U4. Errors shown in plain language

**Depends on:** U1.

**Steps:**
1. Start a new draft with the `V4-huge-prd.md` text, choose `TEST`, and click **Propose epics**.
   → `U4-01-too-large.png`
2. Set `VLLM_BASE_URL` to an unused port (for example `http://localhost:9/v1`) and restart. Click **Propose epics** on a small draft.
   → `U4-02-model-unavailable.png`
3. Empty `JIRA_FLAVOR` (so `/api/health` reports no Jira flavor) and restart. Open a new draft's Spec step.
   → `U4-03-jira-not-configured.png`

**Pass when:**
- Step 1 shows "The PRD is too large for the model's context window." with both the token estimate and the model's limit.
- Step 2 shows "The model server is unavailable." with the reason.
- Step 3 shows the notice "Jira creation is not configured on this server. …" and a **Jira project key** text field instead of the project list. The header reads "Jira: not configured".
- No error is shown only as raw JSON.

Restore `.env` afterwards and restart.

**Evidence:** `U4-01` … `U4-03`.

### U5. Settings: edit, refuse, conflict, diff, restore, and provenance

**Depends on:** U1. The provenance step needs V3 as well.

**Steps.** Use a second browser tab where noted.

1. Click **Settings** in the header. Check the page opens on the **Breakdown rules** tab, the line "Active: version N by …" is shown, and the History table lists the versions (version 1 by `seed`).
   → `U5-01-settings.png`
2. In the **Breakdown rules** text, add a line `Stories are at most 5 points.`. Check **Save as version N+1** stays disabled until **Your name** is filled. Fill it, add a **Note (optional)**, and click **Save as version N+1**. Check the message "Saved as version N+1. It applies to the next proposal or run." and the new top row in History.
   → `U5-02-saved.png`
3. Open the **Tickets prompt** tab. Check the "Placeholders this prompt can use" box lists `{{rules}}`, `{{schema}}` and `{{epic}}` as *(required)*. Delete `{{epic}}` from the text and save. Check the page says "This version was not saved: fix these problems first." with "required placeholder {{epic}} is missing", and the text still holds your edit. Click **Discard changes**.
   → `U5-03-refused.png`
4. **Conflict:** open the **Breakdown rules** tab in a second browser tab. Save a change there. Back in the first tab, make a different change and save. Check the message "Someone saved a newer version (vM by …) since you opened this one." and click **Load the newer version (discard my edits)**. The text must now show the second tab's version.
   → `U5-04-conflict.png`
5. **Diff:** in History, click **Diff with previous** on the newest version. Check added lines are marked `+` (green) and removed lines `−` (red, struck through). Then click **Diff with active** on version 1.
   → `U5-05-diff.png`
6. **Restore:** click **Restore** on version 1 and accept the confirmation ("Make version 1 of the Breakdown rules active again? It becomes version K; nothing is deleted."). Check "Restored version 1 as version K.", the editor shows version 1's text, and the top History row has the note "Restored version 1".
   → `U5-06-restored.png`
7. **Provenance:** save one more rules version (any harmless change, for example a trailing line), so the active rules version is known. Then create a new draft, paste `backend/tests/fixtures/sample_prd.md`, propose epics and generate tickets. On **3. Review the tickets**, check the line "Generated with rules vK · epics prompt vE · tickets prompt vT · model <V1 model>" names the versions now active in Settings.
   → `U5-07-provenance.png`

**Pass when:** every check in steps 1–7 holds, and the console shows no errors throughout. Record the version numbers you created in the notes.

**Evidence:** `U5-01` … `U5-07`.

### U6. Review warnings

**Depends on:** U2 (a draft with real proposed tickets), or any draft on the Tickets step.

**Steps:**
1. Open a draft on **3. Review the tickets**. Check the box **Review warnings (N)** is shown below the tickets. If N is 0, it says "No warnings: …".
   → `U6-01-warnings.png`
2. Change one ticket's **Summary** to exactly another ticket's summary. Check a warning "Duplicate tickets: X and Y have the same summary" appears, and that **Continue to dry-run** stays enabled. Click **Go to X** and check the cursor lands in X's summary.
   → `U6-02-duplicate.png`
3. Make a cycle: on ticket A tick ticket B under **Depends on**, and on B tick A. Check a warning "Dependency cycle: A → B → A" appears (A is the earlier ticket in the list).
   → `U6-03-cycle.png`
4. In **Settings → Review checks**, set **Maximum tickets per epic** to 1 and save. Back on the draft (reload it), check each epic with 2 or more tickets has the warning "Epic E… has N tickets, more than the limit of 1". Restore the previous Review checks version afterwards (History → **Restore**).
   → `U6-04-limit.png`
5. Undo the duplicate and the cycle. On **4. Dry-run**, check the warnings box is there too. Click **Create …** and check that the confirmation mentions the open warnings only when there are some. Cancel it: don't create.
   → `U6-05-dry-run.png`

**Pass when:** every check in steps 1–5 holds, warnings never disable a button, and the console shows no errors.

**Evidence:** `U6-01` … `U6-05`.

---

## D. Deployment (milestone 5)

### D1. Run with Docker Compose against the real vLLM and Jira

**Depends on:** P1, V1, J1. It runs the same `backend/.env` as the earlier checks, inside a container. Stop any backend you started by hand first (`pkill -f "uvicorn spec2backlog" || true`), so port 8000 is free.

**Steps:**
```bash
cd <repo root>
grep -E '^(FRONTEND_DIST_DIR|SEED_CONTENT_DIR|DATABASE_PATH)=.+' backend/.env && echo "REMOVE these three: the image sets them"
docker compose up -d --build 2>&1 | tail -5 > "$EVID/D1-up.txt"
sleep 30; docker compose ps > "$EVID/D1-ps.txt"                          # STATUS must show (healthy)
curl -sS http://localhost:8000/api/health | tee "$EVID/D1-health.json"
curl -sS http://localhost:8000/api/jira/projects | python3 -m json.tool > "$EVID/D1-projects.json"
curl -sS -X POST http://localhost:8000/api/propose/epics -H 'Content-Type: application/json' -H 'X-Request-ID: d1-propose' \
  -d "$(python3 -c 'import json;print(json.dumps({"spec_text":open("backend/tests/fixtures/sample_prd.md").read()+"\nD1-MARKER","project_key":"TEST"}))')" \
  | python3 -c 'import json,sys;d=json.load(sys.stdin);print(len(d.get("epics",[])),"epics; versions",d.get("versions"))' | tee "$EVID/D1-propose.txt"
docker compose logs --no-log-prefix > "$EVID/D1-logs.txt"
grep -c "d1-propose" "$EVID/D1-logs.txt"; grep -c "D1-MARKER" "$EVID/D1-logs.txt"     # expect ≥1, then 0
docker compose exec -T spec2backlog id > "$EVID/D1-user.txt"
docker compose down && docker compose up -d && sleep 30
curl -sS http://localhost:8000/api/settings | python3 -m json.tool > "$EVID/D1-settings-after-restart.json"
```

The volume holds the earlier checks' data only if it was created now. That's fine: D1 needs only Settings and the draft list to survive the restart.

**Pass when:**
- `D1-ps.txt` shows the service `(healthy)`.
- `D1-health.json` names the real model (V1) and the Jira flavor.
- `D1-projects.json` lists `TEST`, so the container reaches Jira.
- `D1-propose.txt` shows 2–8 epics and the Settings versions, so the container reaches vLLM.
- The logs contain the request ID `d1-propose`, and **0** occurrences of `D1-MARKER`.
- `D1-user.txt` shows `uid=10001(app)`, not root.
- After `down` / `up -d`, `D1-settings-after-restart.json` still lists all five documents with the same versions.
- No Jira issues were created by this check.

**On failure:**
- Unhealthy: run `docker compose logs`. A startup error names the setting.
- `/api/jira/projects` or the proposal fails only inside the container: the container cannot resolve or reach the host. Use names or IPs reachable from containers in `backend/.env`, and check proxies and DNS.

**Evidence:** `D1-up.txt`, `D1-ps.txt`, `D1-health.json`, `D1-projects.json`, `D1-propose.txt`, `D1-logs.txt`, `D1-user.txt`, `D1-settings-after-restart.json`.

---

## Results

Fill one row per check. Keep the notes short but exact: values set, errors seen, timings.

| Check | Result | Date | By | Evidence files | Notes (values set, errors, timings) |
|---|---|---|---|---|---|
| P1 | NOT RUN | | | | commit: |
| V1 | NOT RUN | | | | VLLM_MODEL= ; VLLM_MAX_CONTEXT_TOKENS= |
| V2 | NOT RUN | | | | |
| V3 | NOT RUN | | | | time: ; retries: |
| V4 | NOT RUN | | | | |
| J1 | NOT RUN | | | | flavor: |
| J2 | NOT RUN | | | | issue_types= ; mapping version: |
| J3 | NOT RUN | | | | epic_link_field= ; epic_name_field= ; story_points_field= ; mapping version: |
| J4 | NOT RUN | | | | |
| J5 | NOT RUN | | | | label: |
| J6 | NOT RUN | | | | direction: |
| J7 | NOT RUN | | | | label: |
| J8 | NOT RUN | | | | label: |
| J9 | NOT RUN | | | | labels removed: |
| U1 | NOT RUN | | | | |
| U2 | NOT RUN | | | | label: ; total time: |
| U3 | NOT RUN | | | | label: |
| U4 | NOT RUN | | | | |
| U5 | NOT RUN | | | | versions created: |
| U6 | NOT RUN | | | | |
| D1 | NOT RUN | | | | image built on: ; health: |

## After these checks: milestone 6

Once sections P, V and J pass (J2, J3 and J6 especially), the evaluation in [`M6_EVAL_HANDOFF.md`](M6_EVAL_HANDOFF.md) can be built and run on this machine.

## Reporting back

When the run is finished, report back with:
- **The results table above,** filled in and committed on a branch. Never commit `.env` or the evidence folder.
- **The settings changes:** every final value in `.env` that differs from `.env.example`. Copy the non-secret ones to `.env.example` and README "Still to confirm" as the **confirmed** values.
- **Every FAIL or BLOCKED check:** the exact error text and the evidence file names. A failure that needs code (for example J6 reversed) becomes an OpenSpec change on the development side.
- **The evidence folder,** shared only through an internal channel.
