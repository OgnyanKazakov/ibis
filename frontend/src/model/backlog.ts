// Pure backlog editing operations. Every function returns a new backlog and
// never mutates its input, so the UI can keep the draft in a reducer.
//
// ID rules (design D8):
// - new epics get E{n}, tickets {epic}-T{n}, sub-tasks {ticket}-S{n}, where n
//   is one past the highest number in use for that prefix ANYWHERE in the
//   backlog (a moved ticket keeps its ID, so E1-T2 may live under E3)
// - moving keeps IDs, so depends_on never needs rewriting
// - deleting a ticket removes it from every other ticket's depends_on

import {
  SUMMARY_MAX_LENGTH,
  type Backlog,
  type Epic,
  type EpicDraft,
  type EpicsProposal,
  type Subtask,
  type Ticket,
} from "../api/types";

export interface Deleted {
  backlog: Backlog;
  /** How many depends_on references to the deleted ticket(s) were removed. */
  removedDependencies: number;
}

// --- Construction -------------------------------------------------------------------

export function fromEpicsProposal(proposal: EpicsProposal): Backlog {
  return {
    project_key: proposal.project_key,
    epics: proposal.epics.map((epic) => ({ ...epic, tickets: [] })),
    open_questions: [...proposal.open_questions],
  };
}

export function emptyEpic(id: string): Epic {
  return { local_id: id, summary: "", goal: "", in_scope: [], out_of_scope: [], acceptance_criteria: [], tickets: [] };
}

export function emptyTicket(id: string): Ticket {
  return {
    local_id: id,
    type: "Story",
    summary: "",
    description: "",
    acceptance_criteria: [],
    estimate_points: null,
    labels: [],
    depends_on: [],
    subtasks: [],
  };
}

export function emptySubtask(id: string): Subtask {
  return { local_id: id, summary: "", description: "" };
}

// --- IDs ---------------------------------------------------------------------------

export function allTickets(backlog: Backlog): Ticket[] {
  return backlog.epics.flatMap((e) => e.tickets);
}

export function allIds(backlog: Backlog): string[] {
  return backlog.epics.flatMap((e) => [
    e.local_id,
    ...e.tickets.flatMap((t) => [t.local_id, ...t.subtasks.map((s) => s.local_id)]),
  ]);
}

const escapeRegExp = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

function nextNumber(ids: string[], prefix: string): number {
  const pattern = new RegExp(`^${escapeRegExp(prefix)}(\\d+)$`);
  let max = 0;
  for (const id of ids) {
    const match = pattern.exec(id);
    if (match) max = Math.max(max, Number(match[1]));
  }
  return max + 1;
}

export function nextEpicId(backlog: Backlog): string {
  return `E${nextNumber(allIds(backlog), "E")}`;
}

export function nextTicketId(backlog: Backlog, epicId: string): string {
  return `${epicId}-T${nextNumber(allIds(backlog), `${epicId}-T`)}`;
}

export function nextSubtaskId(backlog: Backlog, ticketId: string): string {
  return `${ticketId}-S${nextNumber(allIds(backlog), `${ticketId}-S`)}`;
}

// --- Lookup helpers ----------------------------------------------------------------

function mapEpics(backlog: Backlog, fn: (epic: Epic) => Epic): Backlog {
  return { ...backlog, epics: backlog.epics.map(fn) };
}

function mapTickets(backlog: Backlog, fn: (ticket: Ticket) => Ticket): Backlog {
  return mapEpics(backlog, (epic) => ({ ...epic, tickets: epic.tickets.map(fn) }));
}

function moveWithin<T>(items: T[], index: number, delta: number): T[] {
  const target = index + delta;
  if (index < 0 || target < 0 || target >= items.length) return items;
  const copy = [...items];
  const [item] = copy.splice(index, 1);
  copy.splice(target, 0, item as T);
  return copy;
}

export function findTicket(backlog: Backlog, ticketId: string): { epic: Epic; ticket: Ticket } | undefined {
  for (const epic of backlog.epics) {
    const ticket = epic.tickets.find((t) => t.local_id === ticketId);
    if (ticket) return { epic, ticket };
  }
  return undefined;
}

// --- Epics -------------------------------------------------------------------------

export function addEpic(backlog: Backlog): Backlog {
  return { ...backlog, epics: [...backlog.epics, emptyEpic(nextEpicId(backlog))] };
}

export function updateEpic(backlog: Backlog, epicId: string, patch: Partial<EpicDraft>): Backlog {
  return mapEpics(backlog, (e) => (e.local_id === epicId ? { ...e, ...patch, local_id: e.local_id } : e));
}

export function moveEpic(backlog: Backlog, epicId: string, delta: number): Backlog {
  const epics = moveWithin(backlog.epics, backlog.epics.findIndex((e) => e.local_id === epicId), delta);
  return epics === backlog.epics ? backlog : { ...backlog, epics };
}

export function deleteEpic(backlog: Backlog, epicId: string): Deleted {
  const epic = backlog.epics.find((e) => e.local_id === epicId);
  if (!epic) return { backlog, removedDependencies: 0 };
  const gone = new Set(epic.tickets.map((t) => t.local_id));
  const remaining = { ...backlog, epics: backlog.epics.filter((e) => e.local_id !== epicId) };
  return removeDependencies(remaining, gone);
}

// --- Tickets -----------------------------------------------------------------------

export function addTicket(backlog: Backlog, epicId: string): Backlog {
  const ticket = emptyTicket(nextTicketId(backlog, epicId));
  return mapEpics(backlog, (e) => (e.local_id === epicId ? { ...e, tickets: [...e.tickets, ticket] } : e));
}

export function updateTicket(backlog: Backlog, ticketId: string, patch: Partial<Omit<Ticket, "local_id">>): Backlog {
  return mapTickets(backlog, (t) => (t.local_id === ticketId ? { ...t, ...patch } : t));
}

export function moveTicket(backlog: Backlog, ticketId: string, delta: number): Backlog {
  return mapEpics(backlog, (e) => {
    const index = e.tickets.findIndex((t) => t.local_id === ticketId);
    return index < 0 ? e : { ...e, tickets: moveWithin(e.tickets, index, delta) };
  });
}

/** Move a ticket to the end of another epic, keeping its ID, fields and sub-tasks. */
export function moveTicketToEpic(backlog: Backlog, ticketId: string, targetEpicId: string): Backlog {
  const found = findTicket(backlog, ticketId);
  if (!found || found.epic.local_id === targetEpicId || !backlog.epics.some((e) => e.local_id === targetEpicId)) {
    return backlog;
  }
  return mapEpics(backlog, (e) => {
    if (e.local_id === found.epic.local_id) return { ...e, tickets: e.tickets.filter((t) => t.local_id !== ticketId) };
    if (e.local_id === targetEpicId) return { ...e, tickets: [...e.tickets, found.ticket] };
    return e;
  });
}

export function deleteTicket(backlog: Backlog, ticketId: string): Deleted {
  const remaining = mapEpics(backlog, (e) => ({ ...e, tickets: e.tickets.filter((t) => t.local_id !== ticketId) }));
  return removeDependencies(remaining, new Set([ticketId]));
}

function removeDependencies(backlog: Backlog, gone: Set<string>): Deleted {
  let removedDependencies = 0;
  const cleaned = mapTickets(backlog, (t) => {
    const kept = t.depends_on.filter((d) => !gone.has(d));
    removedDependencies += t.depends_on.length - kept.length;
    return kept.length === t.depends_on.length ? t : { ...t, depends_on: kept };
  });
  return { backlog: cleaned, removedDependencies };
}

/** Tickets a given ticket may depend on: every other ticket in the backlog. */
export function dependencyOptions(backlog: Backlog, ticketId: string): { id: string; summary: string }[] {
  return allTickets(backlog)
    .filter((t) => t.local_id !== ticketId)
    .map((t) => ({ id: t.local_id, summary: t.summary }));
}

// --- Sub-tasks ---------------------------------------------------------------------

export function addSubtask(backlog: Backlog, ticketId: string): Backlog {
  const subtask = emptySubtask(nextSubtaskId(backlog, ticketId));
  return mapTickets(backlog, (t) => (t.local_id === ticketId ? { ...t, subtasks: [...t.subtasks, subtask] } : t));
}

function mapSubtasks(backlog: Backlog, fn: (subtasks: Subtask[]) => Subtask[], subtaskId: string): Backlog {
  return mapTickets(backlog, (t) => (t.subtasks.some((s) => s.local_id === subtaskId) ? { ...t, subtasks: fn(t.subtasks) } : t));
}

export function updateSubtask(backlog: Backlog, subtaskId: string, patch: Partial<Omit<Subtask, "local_id">>): Backlog {
  return mapSubtasks(backlog, (subs) => subs.map((s) => (s.local_id === subtaskId ? { ...s, ...patch } : s)), subtaskId);
}

export function moveSubtask(backlog: Backlog, subtaskId: string, delta: number): Backlog {
  return mapSubtasks(
    backlog,
    (subs) => moveWithin(subs, subs.findIndex((s) => s.local_id === subtaskId), delta),
    subtaskId,
  );
}

export function deleteSubtask(backlog: Backlog, subtaskId: string): Backlog {
  return mapSubtasks(backlog, (subs) => subs.filter((s) => s.local_id !== subtaskId), subtaskId);
}

// --- Validation (mirrors schema/backlog.py) -----------------------------------------

export interface Problem {
  /** The item the problem is on: an epic, ticket or sub-task ID, or "project". */
  itemId: string;
  field: string;
  message: string;
}

/** The DOM id of a field's input, used to jump to a problem. */
export const fieldDomId = (itemId: string, field: string) => `field-${itemId}-${field}`;

function summaryProblem(itemId: string, kind: string, summary: string): Problem | null {
  if (!summary.trim()) return { itemId, field: "summary", message: `${kind} ${itemId} has an empty summary` };
  if (summary.length > SUMMARY_MAX_LENGTH) {
    return {
      itemId,
      field: "summary",
      message: `${kind} ${itemId} summary is ${summary.length} characters (max ${SUMMARY_MAX_LENGTH})`,
    };
  }
  return null;
}

/** Exactly what the backend's Backlog model rejects; anything here blocks the dry-run. */
export function validate(backlog: Backlog): Problem[] {
  const problems: (Problem | null)[] = [];
  if (!backlog.project_key.trim()) {
    problems.push({ itemId: "project", field: "project_key", message: "The Jira project key is empty" });
  }
  for (const epic of backlog.epics) {
    problems.push(summaryProblem(epic.local_id, "Epic", epic.summary));
    for (const ticket of epic.tickets) {
      problems.push(summaryProblem(ticket.local_id, "Ticket", ticket.summary));
      if (ticket.acceptance_criteria.length === 0) {
        problems.push({
          itemId: ticket.local_id,
          field: "acceptance_criteria",
          message: `Ticket ${ticket.local_id} has no acceptance criteria`,
        });
      }
      for (const subtask of ticket.subtasks) problems.push(summaryProblem(subtask.local_id, "Sub-task", subtask.summary));
    }
  }
  const seen = new Set<string>();
  for (const id of allIds(backlog)) {
    if (seen.has(id)) problems.push({ itemId: id, field: "local_id", message: `ID ${id} is used more than once` });
    seen.add(id);
  }
  return problems.filter((p): p is Problem => p !== null);
}

export interface ValidationDetail {
  loc: (string | number)[];
  msg: string;
}

/** Turn a FastAPI 422 `detail` list for a backlog into problems on the matching items. */
export function problemsFromDetail(backlog: Backlog, detail: ValidationDetail[]): Problem[] {
  return detail.map((d) => {
    const loc = d.loc[0] === "body" ? d.loc.slice(1) : d.loc;
    const path = loc[0] === "backlog" ? loc.slice(1) : loc;
    let itemId = "project";
    let field = String(path[path.length - 1] ?? "backlog");
    const [, e, , t, , s] = path;
    const epic = typeof e === "number" ? backlog.epics[e] : undefined;
    const ticket = epic && typeof t === "number" ? epic.tickets[t] : undefined;
    const subtask = ticket && typeof s === "number" ? ticket.subtasks[s] : undefined;
    const item = subtask ?? ticket ?? epic;
    if (item) {
      itemId = item.local_id;
      const afterItem = path[subtask ? 6 : ticket ? 4 : 2];
      if (typeof afterItem === "string") field = afterItem;
    }
    return { itemId, field, message: `${item ? `${itemId} ${field}` : path.join(".")}: ${d.msg}` };
  });
}

// --- Summary counts ------------------------------------------------------------------

export function counts(backlog: Backlog) {
  const tickets = allTickets(backlog);
  return {
    epics: backlog.epics.length,
    tickets: tickets.length,
    subtasks: tickets.reduce((n, t) => n + t.subtasks.length, 0),
    dependencies: tickets.reduce((n, t) => n + t.depends_on.length, 0),
  };
}
