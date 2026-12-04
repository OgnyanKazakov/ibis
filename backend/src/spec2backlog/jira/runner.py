"""Executes create plans against Jira: preflight, sequential creation, stop on
first failure, and duplicate-free resume.

Item states:
- ``planned``: not attempted yet
- ``in_progress``: request sent and outcome unknown (e.g. lost response);
  resume reconciles it via the run label before creating anything
- ``created``: done, with the Jira key recorded
- ``failed``: Jira rejected the request; resume retries it
- ``skipped``: unresolvable dependency, never sent

The Jira mapping (issue types, fields, link type) comes from Settings. A run
records the version and a snapshot when it starts. Once it has created
anything, it keeps using that snapshot, so a later mapping edit can't change a
half-finished run. While it has created nothing (e.g. after a failed
preflight) it takes the active mapping, so "fix the mapping, then resume" works.

Start and resume either block until the run ends, or, with ``background``,
return at once while a task executes the run; progress is then read with
``get``. Either way one lock per run serializes execution. In the background
case the request takes the lock and the task releases it, so a second request
arriving before the task starts is still rejected as busy.
"""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from collections.abc import Callable

from pydantic import BaseModel

from spec2backlog.config import Settings
from spec2backlog.jira.client import JiraClient, Project
from spec2backlog.jira.errors import JiraError, JiraNotConfiguredError, JiraRequestError, JiraUnavailableError
from spec2backlog.jira.plan import Plan, Step, build_plan, substitute
from spec2backlog.logging_setup import log_event
from spec2backlog.schema import Backlog
from spec2backlog.storage.runs import ItemRecord, RunRecord, RunStore
from spec2backlog.versions.mapping import SETTINGS_LABELS, JiraMapping

MappingSource = Callable[[], tuple[int | None, JiraMapping]]

log = logging.getLogger("spec2backlog.jira")



class RunNotFoundError(LookupError):
    pass


class RunBusyError(RuntimeError):
    pass


class ItemView(BaseModel):
    ordinal: int
    local_id: str
    kind: str
    state: str
    key: str | None
    url: str | None
    error: str | None


class RunView(BaseModel):
    id: str
    label: str
    project_key: str
    flavor: str
    status: str
    error: str | None
    created_at: str
    updated_at: str
    draft_id: str | None
    mapping_version: int | None  # the Jira mapping version the run is pinned to
    mapping_versions: list[int]  # every version it used, in order
    active_mapping_version: int | None  # the active version in Settings now
    counts: dict[str, int]
    items: list[ItemView]


class JiraRunService:
    def __init__(
        self,
        settings: Settings,
        store: RunStore,
        client_factory: Callable[[], JiraClient] | None = None,
        mapping_source: MappingSource | None = None,
    ) -> None:
        self.settings = settings
        self.store = store
        self._client_factory = client_factory or (lambda: JiraClient(settings))
        # The active Jira mapping and its Settings version. Without a store (tests, tools): the .env seed values.
        self._mapping_source: MappingSource = mapping_source or (lambda: (None, JiraMapping.from_settings(settings)))
        self._locks: dict[str, asyncio.Lock] = {}
        self._tasks: set[asyncio.Task[None]] = set()

    # --- Public API --------------------------------------------------------

    def plan(self, backlog: Backlog) -> Plan:
        version, mapping = self._mapping_source()
        return build_plan(backlog, self.settings, mapping, version)

    async def list_projects(self) -> list[Project]:
        async with self._client_factory() as client:
            return await client.list_projects()

    def get(self, run_id: str) -> RunView:
        return self._view(self._load(run_id))

    async def start(self, backlog: Backlog, *, draft_id: str | None = None, background: bool = False) -> RunView:
        missing = self.settings.jira_missing_settings()
        if missing:
            raise JiraNotConfiguredError(missing)
        version, mapping = self._mapping_source()
        plan = build_plan(backlog, self.settings, mapping, version)
        run_id = uuid.uuid4().hex
        n = len(plan.steps)
        items = [ItemRecord(s.ordinal, s.local_id, s.kind, "planned") for s in plan.steps] + [
            ItemRecord(n + i, f"{s.local_id}>{s.depends_on}", "link", "skipped", error=s.reason)
            for i, s in enumerate(plan.skipped_links, 1)
        ]
        self.store.create_run(
            run_id=run_id,
            label=f"s2b-{uuid.uuid4().hex[:8]}",
            project_key=backlog.project_key,
            flavor=plan.flavor,
            backlog_json=backlog.model_dump_json(),
            items=items,
            draft_id=draft_id,
            mapping_version=version,
            mapping_json=mapping.model_dump_json(),
        )
        return await self._launch(run_id, background)

    async def resume(self, run_id: str, *, background: bool = False, use_current_mapping: bool = False) -> RunView:
        self._load(run_id)
        return await self._launch(run_id, background, use_current_mapping)

    async def wait_idle(self) -> None:
        """Wait for every background run to finish (tests and shutdown)."""
        while self._tasks:
            await asyncio.gather(*list(self._tasks), return_exceptions=True)

    # --- Execution ---------------------------------------------------------

    def _load(self, run_id: str) -> RunRecord:
        run = self.store.get_run(run_id)
        if run is None:
            raise RunNotFoundError(run_id)
        return run

    async def _launch(self, run_id: str, background: bool, use_current_mapping: bool = False) -> RunView:
        lock = self._locks.setdefault(run_id, asyncio.Lock())
        if lock.locked():
            raise RunBusyError(f"Run {run_id} is already executing")
        await lock.acquire()  # free, so this completes without yielding: no race with another request
        if not background:
            try:
                return await self._execute_locked(run_id, use_current_mapping)
            finally:
                lock.release()
        task = asyncio.create_task(
            self._execute_in_background(run_id, lock, use_current_mapping), name=f"jira-run-{run_id}"
        )
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return self.get(run_id)

    async def _execute_in_background(self, run_id: str, lock: asyncio.Lock, use_current_mapping: bool) -> None:
        try:
            await self._execute_locked(run_id, use_current_mapping)
        except Exception:  # the run record already says partial; nobody awaits this task
            log.exception("Background Jira run %s stopped unexpectedly", run_id)
        finally:
            lock.release()

    async def _execute_locked(self, run_id: str, use_current_mapping: bool = False) -> RunView:
        view = await self._execute_run(run_id, use_current_mapping)
        log_event(log, "run.end", run=run_id, label=view.label, status=view.status, **view.counts)
        return view

    async def _execute_run(self, run_id: str, use_current_mapping: bool) -> RunView:
        run = self._load(run_id)
        if all(i.state in ("created", "skipped") for i in run.items):
            if run.status != "completed":
                self.store.set_status(run_id, "completed")
            return self.get(run_id)

        mapping, version = self._run_mapping(run, use_current_mapping)
        plan = build_plan(Backlog.model_validate_json(run.backlog_json), self.settings, mapping, version)
        steps = {s.ordinal: s for s in plan.steps}
        log_event(
            log,
            "run.start",
            run=run_id,
            label=run.label,
            project=run.project_key,
            items=len(run.items),
            already_created=sum(1 for i in run.items if i.state == "created"),
            mapping_version=version,
            draft=run.draft_id,
        )
        self.store.set_status(run_id, "running")
        try:
            async with self._client_factory() as client:
                problem = await self._preflight(client, plan, mapping)
                if problem:
                    log_event(log, "run.preflight failed", logging.WARNING, run=run_id)
                    self.store.set_status(run_id, "failed_preflight", problem)
                    return self.get(run_id)
                await self._run_items(client, run, steps, mapping)
        except JiraError as exc:
            self.store.set_status(run_id, "partial", str(exc))
        except BaseException:
            self.store.set_status(run_id, "partial", "Interrupted unexpectedly; resume to continue.")
            raise
        return self.get(run_id)

    def _run_mapping(self, run: RunRecord, use_current: bool = False) -> tuple[JiraMapping, int | None]:
        """The run's pinned mapping once it has created anything, unless the TL asked for the
        current one; otherwise the active mapping, which becomes the run's new pin."""
        if not use_current and run.mapping_json and any(i.state == "created" for i in run.items):
            return JiraMapping.model_validate_json(run.mapping_json), run.mapping_version
        version, mapping = self._mapping_source()
        self.store.set_mapping(run.id, version, mapping.model_dump_json())
        return mapping, version

    async def _preflight(self, client: JiraClient, plan: Plan, mapping: JiraMapping) -> str | None:
        try:
            available = await client.project_issue_types(plan.project_key)
        except JiraRequestError as exc:
            if exc.status == 404:
                return f"Project {plan.project_key} does not exist or is not visible to the Jira service account."
            raise
        problems = []
        for name in plan.issue_types:
            if name not in available:
                fields = [SETTINGS_LABELS[kind] for kind, mapped in mapping.issue_types.items() if mapped == name]
                problems.append(
                    f'Project {plan.project_key} has no issue type "{name}" '
                    f"(change {' / '.join(fields)}; available: {', '.join(available)})"
                )
        return "; ".join(problems) or None

    async def _run_items(self, client: JiraClient, run: RunRecord, steps: dict[int, Step], mapping: JiraMapping) -> None:
        keys = {i.local_id: i.jira_key for i in run.items if i.state == "created" and i.jira_key}
        recorded = set(keys.values())
        for item in run.items:
            if item.state in ("created", "skipped"):
                continue
            step = steps[item.ordinal]

            if item.state == "in_progress":  # outcome unknown: reconcile before any create
                found, key = await self._reconcile(client, run, step, keys, recorded, mapping)
                if found:
                    log_event(log, "run.item adopted", run=run.id, local_id=step.local_id, kind=step.kind, key=key)
                    self.store.mark_item(run.id, item.ordinal, "created", jira_key=key)
                    if key:
                        keys[step.local_id] = key
                        recorded.add(key)
                    continue

            self.store.mark_item(run.id, item.ordinal, "in_progress")
            body = substitute(step.body, keys, run.label)
            try:
                if step.kind == "link":
                    await client.create_link(body)
                    key = None
                else:
                    key = await client.create_issue(body)
            except JiraUnavailableError as exc:
                # The request may or may not have reached Jira: keep in_progress for reconciliation.
                log_event(log, "run.item outcome unknown", logging.WARNING, run=run.id, local_id=step.local_id, kind=step.kind)
                self.store.mark_item(run.id, item.ordinal, "in_progress", error=f"Outcome unknown: {exc}")
                self.store.set_status(run.id, "partial", str(exc))
                return
            except JiraRequestError as exc:
                log_event(
                    log, "run.item failed", logging.WARNING, run=run.id, local_id=step.local_id, kind=step.kind, jira_status=exc.status
                )
                self.store.mark_item(run.id, item.ordinal, "failed", error=str(exc))
                self.store.set_status(run.id, "partial", str(exc))
                return
            self.store.mark_item(run.id, item.ordinal, "created", jira_key=key)
            log_event(log, "run.item created", run=run.id, local_id=step.local_id, kind=step.kind, key=key)
            if key:
                keys[step.local_id] = key
                recorded.add(key)
        self.store.set_status(run.id, "completed")

    async def _reconcile(
        self,
        client: JiraClient,
        run: RunRecord,
        step: Step,
        keys: dict[str, str],
        recorded: set[str],
        mapping: JiraMapping,
    ) -> tuple[bool, str | None]:
        if step.kind == "link":
            assert step.blocker and step.dependent
            dependent, blocker = keys[step.dependent], keys[step.blocker]
            links = await client.issue_links(dependent)
            exists = any(lk.type_name == mapping.link_type and lk.other_key == blocker for lk in links)
            return exists, None
        for issue in await client.search_by_label(run.project_key, run.label):
            if issue.key not in recorded and issue.summary == step.summary:
                return True, issue.key
        return False, None

    # --- Views -------------------------------------------------------------

    def _view(self, run: RunRecord) -> RunView:
        base = (self.settings.jira_base_url or "").rstrip("/")
        counts: dict[str, int] = {}
        items = []
        for i in run.items:
            counts[i.state] = counts.get(i.state, 0) + 1
            url = f"{base}/browse/{i.jira_key}" if i.jira_key and base else None
            items.append(
                ItemView(
                    ordinal=i.ordinal, local_id=i.local_id, kind=i.kind, state=i.state,
                    key=i.jira_key, url=url, error=i.error,
                )
            )
        return RunView(
            id=run.id, label=run.label, project_key=run.project_key, flavor=run.flavor, status=run.status,
            error=run.error, created_at=run.created_at, updated_at=run.updated_at, draft_id=run.draft_id,
            mapping_version=run.mapping_version,
            mapping_versions=json.loads(run.mapping_history) if run.mapping_history else [],
            active_mapping_version=self._mapping_source()[0],
            counts=counts, items=items,
        )
