// Non-blocking review warnings (review-warnings spec). Pure functions, so the
// Tickets and Dry-run steps can recompute them on every edit.
// Blocking problems (empty or overlong summaries, missing acceptance criteria)
// stay in model/backlog.ts validate().

import type { Backlog, Ticket } from "../api/types";

export interface ReviewChecks {
  max_tickets_per_epic: number;
  near_duplicate_similarity: number;
}

export const DEFAULT_REVIEW_CHECKS: ReviewChecks = { max_tickets_per_epic: 12, near_duplicate_similarity: 0.85 };

export type WarningKind = "epic_too_big" | "epic_empty" | "duplicate" | "near_duplicate" | "missing_dependency" | "cycle";

export interface ReviewWarning {
  kind: WarningKind;
  message: string;
  /** Items the warning is about, for jump links (first = where to jump). */
  itemIds: string[];
}

/** Lowercase, punctuation to spaces, whitespace collapsed. */
export function normalizeSummary(summary: string): string {
  return summary
    .toLowerCase()
    .replace(/[^\p{L}\p{N}\s]/gu, " ")
    .replace(/\s+/g, " ")
    .trim();
}

function bigrams(text: string): Map<string, number> {
  const counts = new Map<string, number>();
  for (let i = 0; i < text.length - 1; i++) {
    const gram = text.slice(i, i + 2);
    counts.set(gram, (counts.get(gram) ?? 0) + 1);
  }
  return counts;
}

/** Dice coefficient on character bigrams of the normalized summaries (0..1). */
export function similarity(a: string, b: string): number {
  const x = normalizeSummary(a);
  const y = normalizeSummary(b);
  if (x === y) return 1;
  if (x.length < 2 || y.length < 2) return 0;
  const bx = bigrams(x);
  const by = bigrams(y);
  let shared = 0;
  for (const [gram, n] of bx) shared += Math.min(n, by.get(gram) ?? 0);
  return (2 * shared) / (x.length - 1 + (y.length - 1));
}

interface Named {
  id: string;
  summary: string;
}

function compareGroup(items: Named[], noun: string, threshold: number, out: ReviewWarning[]): void {
  for (let i = 0; i < items.length; i++) {
    for (let j = i + 1; j < items.length; j++) {
      const a = items[i]!;
      const b = items[j]!;
      if (!normalizeSummary(a.summary) || !normalizeSummary(b.summary)) continue; // empty: a blocking problem already
      const score = similarity(a.summary, b.summary);
      if (score === 1) {
        out.push({ kind: "duplicate", message: `Duplicate ${noun}: ${a.id} and ${b.id} have the same summary`, itemIds: [a.id, b.id] });
      } else if (score >= threshold) {
        out.push({
          kind: "near_duplicate",
          message: `Near-duplicate ${noun}: ${a.id} and ${b.id} (${Math.round(score * 100)}% similar)`,
          itemIds: [a.id, b.id],
        });
      }
    }
  }
}

function findCycles(tickets: Ticket[]): string[][] {
  const order = new Map(tickets.map((t, i) => [t.local_id, i]));
  const deps = new Map(tickets.map((t) => [t.local_id, [...new Set(t.depends_on)].filter((d) => order.has(d))]));
  const state = new Map<string, "active" | "done">();
  const stack: string[] = [];
  const found = new Map<string, string[]>();

  const visit = (id: string) => {
    state.set(id, "active");
    stack.push(id);
    for (const dep of deps.get(id) ?? []) {
      if (state.get(dep) === "active") {
        const cycle = stack.slice(stack.indexOf(dep));
        // Rotate to start at the earliest ticket in backlog order, then de-duplicate.
        const start = cycle.reduce((best, cur) => (order.get(cur)! < order.get(best)! ? cur : best));
        const rotated = [...cycle.slice(cycle.indexOf(start)), ...cycle.slice(0, cycle.indexOf(start))];
        const key = [...rotated].sort().join("|");
        if (!found.has(key)) found.set(key, rotated);
      } else if (!state.has(dep)) {
        visit(dep);
      }
    }
    stack.pop();
    state.set(id, "done");
  };
  for (const t of tickets) if (!state.has(t.local_id)) visit(t.local_id);
  return [...found.values()].sort((a, b) => order.get(a[0]!)! - order.get(b[0]!)!);
}

export function reviewWarnings(backlog: Backlog, checks: ReviewChecks = DEFAULT_REVIEW_CHECKS): ReviewWarning[] {
  const out: ReviewWarning[] = [];
  const tickets = backlog.epics.flatMap((e) => e.tickets);

  // Epic size
  const anyTickets = tickets.length > 0;
  for (const epic of backlog.epics) {
    const n = epic.tickets.length;
    if (n > checks.max_tickets_per_epic) {
      out.push({
        kind: "epic_too_big",
        message: `Epic ${epic.local_id} has ${n} tickets, more than the limit of ${checks.max_tickets_per_epic}`,
        itemIds: [epic.local_id],
      });
    } else if (n === 0 && anyTickets) {
      out.push({ kind: "epic_empty", message: `Epic ${epic.local_id} has no tickets`, itemIds: [epic.local_id] });
    }
  }

  // Duplicates
  const threshold = checks.near_duplicate_similarity;
  compareGroup(backlog.epics.map((e) => ({ id: e.local_id, summary: e.summary })), "epics", threshold, out);
  compareGroup(tickets.map((t) => ({ id: t.local_id, summary: t.summary })), "tickets", threshold, out);
  for (const t of tickets) {
    compareGroup(t.subtasks.map((s) => ({ id: s.local_id, summary: s.summary })), `sub-tasks of ${t.local_id}`, threshold, out);
  }

  // Dependencies
  const ticketIds = new Set(tickets.map((t) => t.local_id));
  for (const t of tickets) {
    for (const dep of new Set(t.depends_on)) {
      if (!ticketIds.has(dep)) {
        out.push({
          kind: "missing_dependency",
          message: `${t.local_id} depends on ${dep}, which is not in the backlog`,
          itemIds: [t.local_id],
        });
      }
    }
  }
  for (const cycle of findCycles(tickets)) {
    out.push({ kind: "cycle", message: `Dependency cycle: ${[...cycle, cycle[0]].join(" → ")}`, itemIds: cycle });
  }
  return out;
}
