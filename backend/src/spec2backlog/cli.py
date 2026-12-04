"""Developer CLI: run both proposal passes on a PRD file and print the backlog JSON.

    python -m spec2backlog.cli propose PRD.md --project KEY [--instructions "..."]
    python -m spec2backlog.cli propose PRD.md --project KEY --fake-responses responses.json

Uses the configured provider (normally the real vLLM box). ``--fake-responses``
takes a JSON list of scripted model responses (pass 1 first, then one per epic in
order) and runs fully offline. The backlog goes to stdout; failures go to stderr.

Exit codes: 0 success, 1 failed, 3 backlog printed but some epics failed.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

from spec2backlog.config import ConfigError, load_settings
from spec2backlog.llm import FakeLLMClient, LLMClient, LLMValidationError, ModelUnavailableError, create_llm_client
from spec2backlog.proposal.budget import ContextBudgetError
from spec2backlog.proposal.service import ProposalInputError, ProposalService
from spec2backlog.proposal.templates import TemplateError
from spec2backlog.schema import Backlog, Epic
from spec2backlog.versions.seed import seed_config
from spec2backlog.versions.source import StoredTemplateSource
from spec2backlog.versions.store import ConfigStore


async def _propose(service: ProposalService, spec: str, project: str, instructions: str | None) -> int:
    epics = await service.propose_epics(spec_text=spec, project_key=project, extra_instructions=instructions)
    if epics.versions:
        print(f"settings: rules v{epics.versions.rules}, epics prompt v{epics.versions.prompt}", file=sys.stderr)
    print(f"pass 1: {len(epics.epics)} epics", file=sys.stderr)
    draft = Backlog(
        project_key=project,
        epics=[Epic(**e.model_dump()) for e in epics.epics],
        open_questions=epics.open_questions,
    )
    result = await service.propose_tickets(spec_text=spec, backlog=draft, extra_instructions=instructions)
    if result.versions:
        print(f"settings: tickets prompt v{result.versions.prompt}", file=sys.stderr)
    print(result.backlog.model_dump_json(indent=2))
    for failure in result.failures:
        print(f"epic {failure.epic_id} failed ({failure.kind}): {failure.message}", file=sys.stderr)
    return 3 if result.failures else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="spec2backlog")
    sub = parser.add_subparsers(dest="command", required=True)
    propose = sub.add_parser("propose", help="Run both passes on a PRD file and print the backlog JSON")
    propose.add_argument("prd", type=Path)
    propose.add_argument("--project", required=True, help="Jira project key")
    propose.add_argument("--instructions", default=None, help="Extra instructions for the model")
    propose.add_argument("--fake-responses", type=Path, default=None, help="JSON list of scripted responses")
    args = parser.parse_args(argv)

    try:
        spec = args.prd.read_text(encoding="utf-8")
        llm: LLMClient
        if args.fake_responses:
            settings = load_settings(llm_provider="fake")
            llm = FakeLLMClient(json.loads(args.fake_responses.read_text(encoding="utf-8")))
        else:
            settings = load_settings()
            llm = create_llm_client(settings)
        # Same prompts and rules as the service: the active Settings versions in DATABASE_PATH.
        config = ConfigStore(settings.database_path)
        seed_config(config, settings)
        service = ProposalService(llm, settings, StoredTemplateSource(config))
        return asyncio.run(_propose(service, spec, args.project, args.instructions))
    except (ConfigError, OSError, ProposalInputError, ContextBudgetError, TemplateError, ModelUnavailableError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except LLMValidationError as exc:
        print(f"error: {exc}\n--- last raw output ---\n{exc.raw}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
