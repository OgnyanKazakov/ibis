// An in-memory stand-in for the backend, installed as globalThis.fetch.
// It follows the real API's contracts (status codes, 409 with the current
// draft, 202 background runs, 422 detail shape) and draws its proposals from
// the backend's own fixture, so UI tests exercise realistic data.

import sample from "../../../backend/tests/fixtures/sample_backlog.json";
import type {
  Backlog,
  ConfigVersion,
  DiffLine,
  Draft,
  DraftCreate,
  DraftSave,
  Epic,
  EpicDraft,
  Health,
  JiraMapping,
  Plan,
  PlanStep,
  Project,
  RunItem,
  RunStatus,
  RunView,
  SettingsContent,
  SettingsDocument,
  Ticket,
} from "../api/types";

export const SAMPLE = sample as unknown as Backlog;

export interface Call {
  method: string;
  path: string;
  body: unknown;
}

interface Reply {
  status: number;
  body?: unknown;
}

interface FakeRun {
  view: Omit<RunView, "active_mapping_version">;
  /** Items advanced per GET while running. */
  perPoll: number;
}

const clone = <T>(value: T): T => structuredClone(value);
let ids = 0;
const newId = (prefix: string) => `${prefix}${(++ids).toString(16).padStart(6, "0")}`;
const stamp = () => new Date(Date.now() + ids).toISOString();

function titleFromSpec(spec: string): string {
  const lines = spec.split("\n").map((l) => l.trim()).filter(Boolean);
  for (const line of lines) {
    if (line.startsWith("#")) {
      const heading = line.replace(/^#+\s*/, "").trim();
      if (heading) return heading.slice(0, 80);
    }
  }
  return lines[0]?.slice(0, 80) ?? "Untitled draft";
}

export class FakeApi {
  calls: Call[] = [];
  drafts = new Map<string, Draft>();
  runs = new Map<string, FakeRun>();
  health: Health = { status: "ok", llm_provider: "fake", model: null, jira_flavor: "cloud" };
  projects: Project[] = [
    { key: "EXP", name: "Expenses" },
    { key: "TEST", name: "Test project" },
  ];
  /** Epic IDs whose ticket generation fails (until removed). */
  failEpics = new Set<string>();
  /** The run item ordinal that Jira rejects, once. */
  failAtOrdinal: number | null = null;
  private once = new Map<string, Reply[]>();
  private lastQuery = "";
  /** Settings documents: every version, oldest first. */
  settings = new Map<SettingsDocument, ConfigVersion[]>(
    (Object.entries(SEED_SETTINGS) as [SettingsDocument, SettingsContent][]).map(([document, content]) => [
      document,
      [{ document, version: 1, content, author: "seed", note: "Seeded", created_at: "2026-12-01T09:00:00Z" }],
    ]),
  );

  install(): this {
    globalThis.fetch = this.fetch;
    return this;
  }

  /** The next request to `route` ("POST /api/propose/epics") gets this reply instead. */
  respondOnce(route: string, status: number, body?: unknown): this {
    const queue = this.once.get(route) ?? [];
    queue.push({ status, body });
    this.once.set(route, queue);
    return this;
  }

  callsTo(route: string): Call[] {
    const [method, path] = route.split(" ");
    return this.calls.filter((c) => c.method === method && c.path === path);
  }

  addDraft(fields: Partial<Draft> = {}): Draft {
    const now = stamp();
    const draft: Draft = {
      id: newId("d"),
      title: "Expense receipts",
      spec_text: "# Expense receipts\nEmployees attach receipts.",
      project_key: "EXP",
      extra_instructions: null,
      step: "spec",
      backlog: null,
      revision: 1,
      created_at: now,
      updated_at: now,
      runs: [],
      proposals: [],
      ...fields,
    };
    this.drafts.set(draft.id, clone(draft));
    return draft;
  }

  fetch: typeof fetch = async (input, init) => {
    const url = new URL(typeof input === "string" ? input : input instanceof URL ? input.href : input.url, "http://ui.test");
    const method = (init?.method ?? "GET").toUpperCase();
    const body = init?.body ? JSON.parse(String(init.body)) : undefined;
    this.calls.push({ method, path: url.pathname, body });
    this.lastQuery = url.search.replace(/^\?/, "");
    const route = `${method} ${url.pathname}`;
    const queued = this.once.get(route)?.shift();
    const reply = queued ?? this.route(method, url.pathname, body);
    const payload = reply.body === undefined ? null : JSON.stringify(reply.body);
    return new Response(payload, {
      status: reply.status,
      headers: payload === null ? undefined : { "Content-Type": "application/json" },
    });
  };

  // --- Routing ------------------------------------------------------------------

  private route(method: string, path: string, body: any): Reply {
    const parts = path.split("/").filter(Boolean); // ["api", ...]
    const key = `${method} /${parts.slice(0, 3).join("/")}`;
    if (method === "GET" && path === "/api/health") return { status: 200, body: this.health };
    if (method === "GET" && path === "/api/jira/projects") return this.listProjects();
    if (method === "POST" && path === "/api/propose/epics") return this.proposeEpics(body);
    if (method === "POST" && path === "/api/propose/tickets") return this.proposeTickets(body);
    if (method === "POST" && path === "/api/jira/plan") return this.planReply(body.backlog);
    if (method === "POST" && path === "/api/jira/runs") return this.startRun(body);
    if (key === "GET /api/jira/runs" && parts.length === 4) return this.getRun(parts[3]!);
    if (key === "POST /api/jira/runs" && parts[4] === "resume") return this.resumeRun(parts[3]!, body);
    if (parts[1] === "settings") return this.settingsRoute(method, parts.slice(2), path, body);
    if (method === "GET" && path === "/api/drafts") return this.listDrafts();
    if (method === "POST" && path === "/api/drafts") return this.createDraft(body);
    if (parts[1] === "drafts" && parts.length === 3) {
      const id = parts[2]!;
      if (method === "GET") return this.getDraft(id);
      if (method === "PUT") return this.saveDraft(id, body);
      if (method === "DELETE") return this.deleteDraft(id);
    }
    return { status: 404, body: { detail: "Not Found" } };
  }

  private listProjects(): Reply {
    if (!this.health.jira_flavor) {
      return {
        status: 503,
        body: { error: "jira_not_configured", message: "Jira is not configured", missing: ["JIRA_FLAVOR"] },
      };
    }
    return { status: 200, body: this.projects };
  }

  // --- Proposal -------------------------------------------------------------------

  private proposeEpics(body: { project_key: string; draft_id?: string | null }): Reply {
    if (body.draft_id && !this.drafts.has(body.draft_id)) return this.noDraft(body.draft_id);
    const epics: EpicDraft[] = SAMPLE.epics.map(({ tickets: _t, ...draft }) => clone(draft));
    const versions = { rules: this.active("rules").version, prompt: this.active("prompt_epics").version };
    this.recordProposal(body.draft_id, "epics", [], versions);
    return {
      status: 200,
      body: { project_key: body.project_key, epics, open_questions: clone(SAMPLE.open_questions), versions, model: "fake" },
    };
  }

  private noDraft(id: string): Reply {
    return { status: 404, body: { error: "draft_not_found", message: `No draft ${id}` } };
  }

  private recordProposal(
    draftId: string | null | undefined,
    pass: "epics" | "tickets",
    epicIds: string[],
    versions: { rules: number; prompt: number },
  ): void {
    const draft = draftId ? this.drafts.get(draftId) : undefined;
    draft?.proposals.unshift({
      id: newId("p"),
      pass,
      epic_ids: epicIds,
      rules_version: versions.rules,
      prompt_version: versions.prompt,
      model: "fake",
      created_at: stamp(),
    });
  }

  private proposeTickets(body: { backlog: Backlog; epic_ids?: string[] | null; draft_id?: string | null }): Reply {
    if (body.draft_id && !this.drafts.has(body.draft_id)) return this.noDraft(body.draft_id);
    const backlog = clone(body.backlog);
    const selected = new Set(body.epic_ids ?? backlog.epics.map((e) => e.local_id));
    const failures = [];
    for (const [index, epic] of backlog.epics.entries()) {
      if (!selected.has(epic.local_id)) continue;
      if (this.failEpics.has(epic.local_id)) {
        epic.tickets = [];
        failures.push({
          epic_id: epic.local_id,
          kind: "invalid_output",
          message: `Model output for ${epic.local_id} was invalid after a retry`,
          errors: ["tickets.0.summary: String should have at most 120 characters"],
        });
        continue;
      }
      epic.tickets = cannedTickets(epic, index);
    }
    const versions = { rules: this.active("rules").version, prompt: this.active("prompt_tickets").version };
    this.recordProposal(body.draft_id, "tickets", [...selected], versions);
    return { status: 200, body: { backlog, failures, versions, model: "fake" } };
  }

  // --- Plan -----------------------------------------------------------------------

  private planReply(backlog: Backlog): Reply {
    const problems = validateLikeBackend(backlog);
    if (problems.length) return { status: 422, body: { detail: problems } };
    return { status: 200, body: { ...buildPlan(backlog), mapping_version: this.active("jira_mapping").version } };
  }

  // --- Runs -----------------------------------------------------------------------

  private startRun(body: { backlog: Backlog; draft_id?: string | null; background?: boolean }): Reply {
    if (body.draft_id && !this.drafts.has(body.draft_id)) {
      return { status: 404, body: { error: "draft_not_found", message: `No draft ${body.draft_id}` } };
    }
    const plan = buildPlan(body.backlog);
    const mappingVersion = this.active("jira_mapping").version;
    const items: RunItem[] = plan.steps.map((s) => ({
      ordinal: s.ordinal,
      local_id: s.local_id,
      kind: s.kind,
      state: "planned",
      key: null,
      url: null,
      error: null,
    }));
    const now = stamp();
    const view: FakeRun["view"] = {
      id: newId("r"),
      label: `s2b-${newId("").padStart(8, "0")}`,
      project_key: body.backlog.project_key,
      flavor: this.health.jira_flavor ?? "cloud",
      status: "pending",
      error: null,
      created_at: now,
      updated_at: now,
      draft_id: body.draft_id ?? null,
      mapping_version: mappingVersion,
      mapping_versions: [mappingVersion],
      counts: { planned: items.length },
      items,
    };
    this.runs.set(view.id, { view, perPoll: 4 });
    if (view.draft_id) {
      const draft = this.drafts.get(view.draft_id)!;
      draft.runs.unshift({ id: view.id, status: view.status, created_at: now });
    }
    return { status: 202, body: this.runView(view) };
  }

  private runView(view: FakeRun["view"]): RunView {
    return { ...clone(view), active_mapping_version: this.active("jira_mapping").version };
  }

  private getRun(id: string): Reply {
    const run = this.runs.get(id);
    if (!run) return { status: 404, body: { error: "run_not_found", message: `No run ${id}` } };
    this.advance(run);
    return { status: 200, body: this.runView(run.view) };
  }

  private resumeRun(id: string, body?: { use_current_mapping?: boolean }): Reply {
    const run = this.runs.get(id);
    if (!run) return { status: 404, body: { error: "run_not_found", message: `No run ${id}` } };
    if (run.view.status === "running") return { status: 409, body: { error: "run_busy", message: "busy" } };
    if (body?.use_current_mapping) {
      const current = this.active("jira_mapping").version;
      run.view.mapping_version = current;
      if (run.view.mapping_versions.at(-1) !== current) run.view.mapping_versions.push(current);
    }
    for (const item of run.view.items) if (item.state === "failed") item.state = "planned";
    this.setStatus(run, run.view.items.every((i) => i.state === "created") ? "completed" : "pending", null);
    return { status: 202, body: this.runView(run.view) };
  }

  /** Each poll moves a background run forward a few items, as a real run would. */
  private advance(run: FakeRun): void {
    const view = run.view;
    if (view.status !== "pending" && view.status !== "running") return;
    this.setStatus(run, "running", null);
    let moved = 0;
    for (const item of view.items) {
      if (item.state !== "planned") continue;
      if (moved === run.perPoll) break;
      moved++;
      if (item.ordinal === this.failAtOrdinal) {
        this.failAtOrdinal = null;
        item.state = "failed";
        item.error = "Jira rejected create issue (400): summary: Simulated failure";
        this.setStatus(run, "partial", item.error);
        return;
      }
      item.state = "created";
      item.error = null;
      if (item.kind !== "link") {
        item.key = `${view.project_key}-${item.ordinal}`;
        item.url = `https://jira.example/browse/${item.key}`;
      }
    }
    if (view.items.every((i) => i.state === "created" || i.state === "skipped")) this.setStatus(run, "completed", null);
  }

  private setStatus(run: FakeRun, status: RunStatus, error: string | null): void {
    const view = run.view;
    view.status = status;
    view.error = error;
    view.updated_at = stamp();
    const counts: RunView["counts"] = {};
    for (const item of view.items) counts[item.state] = (counts[item.state] ?? 0) + 1;
    view.counts = counts;
    if (view.draft_id) {
      const entry = this.drafts.get(view.draft_id)?.runs.find((r) => r.id === view.id);
      if (entry) entry.status = status;
    }
  }

  // --- Drafts ---------------------------------------------------------------------

  private listDrafts(): Reply {
    const list = [...this.drafts.values()]
      .sort((a, b) => b.updated_at.localeCompare(a.updated_at))
      .map(({ id, title, project_key, step, revision, updated_at }) => ({
        id,
        title,
        project_key,
        step,
        revision,
        updated_at,
      }));
    return { status: 200, body: list };
  }

  private createDraft(body: DraftCreate): Reply {
    const draft = this.addDraft({
      title: body.title?.trim() || titleFromSpec(body.spec_text),
      spec_text: body.spec_text,
      project_key: body.project_key,
      extra_instructions: body.extra_instructions ?? null,
      step: body.step ?? "spec",
      backlog: body.backlog ?? null,
    });
    return { status: 201, body: clone(this.drafts.get(draft.id)) };
  }

  private getDraft(id: string): Reply {
    const draft = this.drafts.get(id);
    return draft
      ? { status: 200, body: clone(draft) }
      : { status: 404, body: { error: "draft_not_found", message: `No draft ${id}` } };
  }

  private saveDraft(id: string, body: DraftSave): Reply {
    const draft = this.drafts.get(id);
    if (!draft) return { status: 404, body: { error: "draft_not_found", message: `No draft ${id}` } };
    if (body.base_revision !== draft.revision) {
      return {
        status: 409,
        body: { error: "draft_conflict", message: "The draft was changed elsewhere since you loaded it.", current: clone(draft) },
      };
    }
    Object.assign(draft, {
      title: body.title.trim() || titleFromSpec(body.spec_text),
      spec_text: body.spec_text,
      project_key: body.project_key,
      extra_instructions: body.extra_instructions,
      step: body.step,
      backlog: clone(body.backlog),
      revision: draft.revision + 1,
      updated_at: stamp(),
    });
    return { status: 200, body: clone(draft) };
  }

  /** Simulates another tab saving the draft. */
  editElsewhere(id: string, change: Partial<Draft>): Draft {
    const draft = this.drafts.get(id)!;
    Object.assign(draft, change, { revision: draft.revision + 1, updated_at: stamp() });
    return clone(draft);
  }

  // --- Settings ------------------------------------------------------------------

  active(document: SettingsDocument): ConfigVersion {
    return this.settings.get(document)!.at(-1)!;
  }

  /** Simulates another architect saving a version. */
  saveSettingElsewhere(document: SettingsDocument, content: SettingsContent, author = "Someone else"): ConfigVersion {
    const versions = this.settings.get(document)!;
    const version = { document, version: versions.length + 1, content: clone(content), author, note: null, created_at: stamp() };
    versions.push(version);
    return clone(version);
  }

  private settingsRoute(method: string, rest: string[], path: string, body: any): Reply {
    if (rest.length === 0 && method === "GET") {
      return { status: 200, body: [...this.settings.keys()].map((d) => withoutContent(this.active(d))) };
    }
    const document = rest[0] as SettingsDocument;
    const versions = this.settings.get(document);
    if (!versions) return { status: 404, body: { error: "unknown_document", message: `No settings document ${document}` } };
    if (rest.length === 1 && method === "GET") return { status: 200, body: clone(this.active(document)) };
    if (rest.length === 1 && method === "PUT") return this.saveSetting(document, body);
    if (rest[1] === "versions" && rest.length === 2) return { status: 200, body: [...versions].reverse().map(withoutContent) };
    const n = Number(rest[2]);
    const found = versions.find((v) => v.version === n);
    if (rest[1] === "versions" && rest.length === 3 && method === "GET") {
      return found ? { status: 200, body: clone(found) } : { status: 404, body: { error: "version_not_found", message: `no version ${n}` } };
    }
    if (rest[1] === "versions" && rest[3] === "restore" && method === "POST") {
      if (!found) return { status: 404, body: { error: "version_not_found", message: `no version ${n}` } };
      return this.saveSetting(document, { ...body, content: found.content, note: `Restored version ${n}` });
    }
    if (rest[1] === "diff") {
      const params = new URL(path.includes("?") ? path : `${path}?${this.lastQuery}`, "http://ui.test").searchParams;
      const from = versions.find((v) => v.version === Number(params.get("from")));
      const toNumber = params.get("to") ? Number(params.get("to")) : this.active(document).version;
      const to = versions.find((v) => v.version === toNumber);
      if (!from || !to) return { status: 404, body: { error: "version_not_found", message: "no such version" } };
      return {
        status: 200,
        body: { document, from_version: from.version, to_version: to.version, lines: lineDiff(asText(from.content), asText(to.content)) },
      };
    }
    return { status: 404, body: { detail: "Not Found" } };
  }

  private saveSetting(document: SettingsDocument, body: { base_version: number; author: string; note?: string | null; content: SettingsContent }): Reply {
    const problems = validateSetting(document, body.content);
    if (!body.author?.trim()) problems.unshift({ field: "author", message: "an author name is required" });
    if (problems.length) {
      return {
        status: 422,
        body: { error: "invalid_settings", message: problems.map((p) => `${p.field}: ${p.message}`).join("; "), problems },
      };
    }
    if (body.base_version !== this.active(document).version) {
      return {
        status: 409,
        body: { error: "settings_conflict", message: "Someone saved a newer version since you loaded this one.", current: clone(this.active(document)) },
      };
    }
    const versions = this.settings.get(document)!;
    const version: ConfigVersion = {
      document,
      version: versions.length + 1,
      content: clone(body.content),
      author: body.author.trim(),
      note: body.note?.trim() || null,
      created_at: stamp(),
    };
    versions.push(version);
    return { status: 201, body: clone(version) };
  }

  private deleteDraft(id: string): Reply {
    if (!this.drafts.delete(id)) return { status: 404, body: { error: "draft_not_found", message: `No draft ${id}` } };
    return { status: 204 };
  }
}

// --- Helpers mirroring backend behaviour ---------------------------------------------

function cannedTickets(epic: Epic, index: number): Ticket[] {
  const source = SAMPLE.epics[index % SAMPLE.epics.length]!.tickets;
  const rename = new Map(source.map((t, i) => [t.local_id, `${epic.local_id}-T${i + 1}`]));
  return source.map((t) => {
    const id = rename.get(t.local_id)!;
    return {
      ...clone(t),
      local_id: id,
      depends_on: t.depends_on.filter((d) => rename.has(d)).map((d) => rename.get(d)!),
      subtasks: t.subtasks.map((s, i) => ({ ...clone(s), local_id: `${id}-S${i + 1}` })),
    };
  });
}

function validateLikeBackend(backlog: Backlog) {
  const problems: { loc: (string | number)[]; msg: string; type: string }[] = [];
  backlog.epics.forEach((epic, e) => {
    if (!epic.summary.trim())
      problems.push({ loc: ["body", "backlog", "epics", e, "summary"], msg: "String should have at least 1 character", type: "string_too_short" });
    epic.tickets.forEach((ticket, t) => {
      if (!ticket.summary)
        problems.push({
          loc: ["body", "backlog", "epics", e, "tickets", t, "summary"],
          msg: "String should have at least 1 character",
          type: "string_too_short",
        });
    });
  });
  return problems;
}

export function buildPlan(backlog: Backlog): Plan {
  const steps: PlanStep[] = [];
  const add = (step: Omit<PlanStep, "ordinal" | "method" | "blocker" | "dependent"> & Partial<PlanStep>) =>
    steps.push({ ordinal: steps.length + 1, method: "POST", blocker: null, dependent: null, ...step });
  const fields = (extra: Record<string, unknown>) => ({ fields: { project: { key: backlog.project_key }, ...extra } });
  const tickets = backlog.epics.flatMap((e) => e.tickets);
  const ids = new Set(tickets.map((t) => t.local_id));
  const types = new Set<string>(["Epic"]);

  for (const epic of backlog.epics)
    add({ local_id: epic.local_id, kind: "epic", path: "/rest/api/2/issue", summary: epic.summary, body: fields({ summary: epic.summary, issuetype: { name: "Epic" } }) });
  for (const epic of backlog.epics)
    for (const t of epic.tickets) {
      types.add(t.type);
      add({
        local_id: t.local_id,
        kind: "ticket",
        path: "/rest/api/2/issue",
        summary: t.summary,
        body: fields({ summary: t.summary, issuetype: { name: t.type }, parent: { key: `\${${epic.local_id}}` } }),
      });
    }
  for (const t of tickets)
    for (const s of t.subtasks) {
      types.add("Sub-task");
      add({
        local_id: s.local_id,
        kind: "subtask",
        path: "/rest/api/2/issue",
        summary: s.summary,
        body: fields({ summary: s.summary, issuetype: { name: "Sub-task" }, parent: { key: `\${${t.local_id}}` } }),
      });
    }
  const skipped = [];
  for (const t of tickets)
    for (const dep of t.depends_on) {
      if (!ids.has(dep)) {
        skipped.push({ local_id: t.local_id, depends_on: dep, reason: "no such ticket in the backlog" });
        continue;
      }
      add({
        local_id: `${t.local_id}>${dep}`,
        kind: "link",
        path: "/rest/api/2/issueLink",
        summary: null,
        blocker: dep,
        dependent: t.local_id,
        body: { type: { name: "Blocks" }, inwardIssue: { key: `\${${dep}}` }, outwardIssue: { key: `\${${t.local_id}}` } },
      });
    }
  return { project_key: backlog.project_key, flavor: "cloud", steps, skipped_links: skipped, issue_types: [...types], mapping_version: null };
}

// --- Settings helpers ------------------------------------------------------------------

export const SEED_MAPPING: JiraMapping = {
  issue_types: { Epic: "Epic", Story: "Story", Task: "Task", Spike: "Spike", Bug: "Bug", "Sub-task": "Sub-task" },
  story_points_field: "",
  epic_link_field: "",
  epic_name_field: "",
  link_type: "Blocks",
  default_labels: [],
};

export const SEED_SETTINGS: Record<SettingsDocument, SettingsContent> = {
  rules: "Stories are at most 8 points.\nTechnical work is a Task.\nUnknowns are a Spike.",
  prompt_epics: "Split the PRD into epics.\n\n{{rules}}\n\n{{schema}}\n\nExtra: {{extra_instructions}}",
  prompt_tickets: "Propose tickets for one epic.\n\n{{rules}}\n\n{{schema}}\n\nEpic: {{epic}}\nOther epics: {{other_epics}}",
  jira_mapping: SEED_MAPPING,
  review_checks: { max_tickets_per_epic: 12, near_duplicate_similarity: 0.85 },
};

const withoutContent = ({ content: _c, ...meta }: ConfigVersion) => clone(meta);
const asText = (content: SettingsContent) => (typeof content === "string" ? content : JSON.stringify(content, null, 2));

const PLACEHOLDERS: Record<string, Record<string, boolean>> = {
  prompt_epics: { rules: true, schema: true, extra_instructions: false },
  prompt_tickets: { rules: true, schema: true, extra_instructions: false, epic: true, other_epics: false },
};

function validateSetting(document: SettingsDocument, content: SettingsContent): { field: string; message: string }[] {
  if (document === "review_checks") {
    const c = content as { max_tickets_per_epic: number; near_duplicate_similarity: number };
    const problems = [];
    if (!Number.isInteger(c.max_tickets_per_epic) || c.max_tickets_per_epic < 1 || c.max_tickets_per_epic > 100) {
      problems.push({ field: "max_tickets_per_epic", message: "Input should be between 1 and 100" });
    }
    if (!(c.near_duplicate_similarity >= 0.5 && c.near_duplicate_similarity <= 1)) {
      problems.push({ field: "near_duplicate_similarity", message: "Input should be between 0.5 and 1.0" });
    }
    return problems;
  }
  if (document === "jira_mapping") {
    const m = content as JiraMapping;
    const problems = [];
    for (const field of ["story_points_field", "epic_link_field", "epic_name_field"] as const) {
      if (m[field] && !/^customfield_\d+$/.test(m[field])) problems.push({ field, message: 'must be empty or look like "customfield_10016"' });
    }
    if (!m.link_type.trim()) problems.push({ field: "link_type", message: "must not be empty" });
    for (const [kind, name] of Object.entries(m.issue_types)) {
      if (!name.trim()) problems.push({ field: `issue_types.${kind}`, message: "must not be empty" });
    }
    return problems;
  }
  const text = content as string;
  if (document === "rules") return text.trim() ? [] : [{ field: "content", message: "the breakdown rules must not be empty" }];
  const allowed = PLACEHOLDERS[document]!;
  const used = new Set([...text.matchAll(/\{\{\s*([A-Za-z_]\w*)\s*\}\}/g)].map((m) => m[1]!));
  const problems = [...used]
    .filter((name) => !(name in allowed))
    .map((name) => ({ field: "content", message: `unknown placeholder(s): ${name}` }));
  for (const [name, required] of Object.entries(allowed)) {
    if (required && !used.has(name)) problems.push({ field: "content", message: `required placeholder {{${name}}} is missing` });
  }
  return problems;
}

/** A small LCS line diff, like the backend's difflib output (removes before adds). */
export function lineDiff(before: string, after: string): DiffLine[] {
  const a = before.split("\n");
  const b = after.split("\n");
  const lcs: number[][] = Array.from({ length: a.length + 1 }, () => new Array<number>(b.length + 1).fill(0));
  for (let i = a.length - 1; i >= 0; i--)
    for (let j = b.length - 1; j >= 0; j--)
      lcs[i]![j] = a[i] === b[j] ? lcs[i + 1]![j + 1]! + 1 : Math.max(lcs[i + 1]![j]!, lcs[i]![j + 1]!);
  const out: DiffLine[] = [];
  let i = 0;
  let j = 0;
  while (i < a.length || j < b.length) {
    if (i < a.length && j < b.length && a[i] === b[j]) {
      out.push({ op: "equal", text: a[i]! });
      i++;
      j++;
    } else if (j < b.length && (i === a.length || lcs[i]![j + 1]! >= lcs[i + 1]![j]!)) {
      out.push({ op: "add", text: b[j]! });
      j++;
    } else {
      out.push({ op: "remove", text: a[i]! });
      i++;
    }
  }
  return out;
}
