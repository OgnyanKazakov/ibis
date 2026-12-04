"""Start the real Spec-to-Backlog app plus a fake Jira, for the Playwright suite.

    backend/.venv/bin/python backend/tests/e2e/serve_e2e.py --port 4173

- The app is the real one (create_app) serving the built UI (frontend/dist, so run
  `npm run build` first), with LLM_PROVIDER=fake and a scripted model built from
  backend/tests/fixtures, and a fresh SQLite database in a temporary folder.
- Jira is tests/e2e/fake_jira_server.py on a free localhost port. Specs find its
  URL at GET /_e2e/jira (served by this launcher only, never by the real app).
- Nothing outside localhost is contacted, and a developer's backend/.env is never
  read: the process runs in the temporary folder with every setting given here.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import sys
import tempfile
from pathlib import Path

TESTS = Path(__file__).resolve().parents[1]
REPO = TESTS.parents[1]
sys.path.insert(0, str(TESTS))  # for `e2e.*`

import uvicorn  # noqa: E402
from fastapi.routing import APIRoute  # noqa: E402

from e2e.fake_jira_server import create_fake_jira  # noqa: E402
from e2e.servers import ThreadedServer  # noqa: E402
from spec2backlog.config import Settings, load_settings  # noqa: E402
from spec2backlog.main import create_app  # noqa: E402

COPIES = 30  # every spec may propose again; the server lives for the whole suite


def write_script(folder: Path) -> Path:
    responses = json.loads((TESTS / "fixtures" / "sample_fake_responses.json").read_text())
    script = {
        "epics": [responses[0]] * COPIES,
        "tickets": {f"E{i}": [responses[i]] * COPIES for i in (1, 2, 3)},
    }
    path = folder / "fake-script.json"
    path.write_text(json.dumps(script))
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port", type=int, default=4173)
    parser.add_argument("--log-level", default="WARNING")
    args = parser.parse_args()

    dist = REPO / "frontend" / "dist"
    if not (dist / "index.html").is_file():
        print(f"error: {dist} has no index.html; run `npm run build` in frontend/ first", file=sys.stderr)
        return 1

    folder = Path(tempfile.mkdtemp(prefix="s2b-e2e-"))
    os.chdir(folder)  # no .env here, so none is read
    for name in Settings.model_fields:  # nor anything from the caller's environment
        os.environ.pop(name.upper(), None)

    jira = ThreadedServer(create_fake_jira()).start()
    settings = load_settings(
        llm_provider="fake",
        llm_fake_script=write_script(folder),
        jira_flavor="cloud",
        jira_base_url=jira.url,
        jira_email="e2e@example.test",
        jira_api_token="e2e-token",
        jira_default_project="LM",
        frontend_dist_dir=dist,
        seed_content_dir=REPO,
        database_path=folder / "e2e.db",
        log_level=args.log_level,
    )
    app = create_app(settings)

    def e2e_jira() -> dict[str, str]:
        return {"url": jira.url}

    # Ahead of the UI catch-all route, which would otherwise answer this path.
    app.router.routes.insert(0, APIRoute("/_e2e/jira", e2e_jira, methods=["GET"]))

    def cleanup() -> None:
        jira.stop()
        shutil.rmtree(folder, ignore_errors=True)

    def on_signal(signum: int, _frame: object) -> None:
        # uvicorn shuts down gracefully, restores this handler, then re-raises the signal.
        cleanup()
        sys.exit(0)

    signal.signal(signal.SIGTERM, on_signal)
    signal.signal(signal.SIGINT, on_signal)

    print(f"E2E_APP_URL=http://127.0.0.1:{args.port}", flush=True)
    print(f"E2E_JIRA_URL={jira.url}", flush=True)
    print(f"E2E_DATA={folder}", flush=True)
    try:
        uvicorn.run(app, host="127.0.0.1", port=args.port, log_level=args.log_level.lower())
    finally:
        cleanup()
    return 0


if __name__ == "__main__":
    sys.exit(main())
