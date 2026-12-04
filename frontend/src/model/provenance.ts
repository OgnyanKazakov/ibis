// Which Settings versions and model generated a draft's backlog, from its proposal records.

import type { DraftProposal, EpicsProposal, TicketsProposal } from "../api/types";

const versions = (values: (number | null)[]) =>
  [...new Set(values.filter((v): v is number => v !== null))].sort((a, b) => a - b);

const describe = (label: string, values: number[], mixedLabel: string) => {
  if (values.length === 0) return null;
  if (values.length === 1) return `${label} v${values[0]}`;
  return `${mixedLabel} differ between epics (${values.map((v) => `v${v}`).join(", ")})`;
};

/**
 * "Generated with rules v4 · epics prompt v2 · tickets prompt v5 · model qwen", or with
 * a note when epics were generated with different versions. Null without records.
 */
export function provenanceText(proposals: DraftProposal[]): string | null {
  const latestEpics = proposals.find((p) => p.pass === "epics");
  if (!latestEpics) return null;
  // Ticket passes since the epics were proposed; the newest record per epic wins.
  const since = proposals.slice(0, proposals.indexOf(latestEpics)).filter((p) => p.pass === "tickets");
  const perEpic = new Map<string, DraftProposal>();
  for (const record of since) for (const id of record.epic_ids) if (!perEpic.has(id)) perEpic.set(id, record);
  const ticketRecords = [...new Set(perEpic.values())];

  const parts = [
    describe("rules", versions([latestEpics.rules_version, ...ticketRecords.map((r) => r.rules_version)]), "rules versions"),
    describe("epics prompt", versions([latestEpics.prompt_version]), "epics prompt versions"),
    describe("tickets prompt", versions(ticketRecords.map((r) => r.prompt_version)), "tickets prompt versions"),
  ];
  const models = [...new Set([latestEpics.model, ...ticketRecords.map((r) => r.model)].filter(Boolean))];
  if (models.length) parts.push(`model ${models.join(", ")}`);
  return `Generated with ${parts.filter(Boolean).join(" · ")}`;
}

/** A local record for a proposal just made, until the draft is reloaded from the server. */
export function localRecord(
  pass: "epics" | "tickets",
  epicIds: string[],
  result: Pick<EpicsProposal | TicketsProposal, "versions" | "model">,
): DraftProposal {
  return {
    id: `local-${Date.now()}-${Math.random().toString(16).slice(2)}`,
    pass,
    epic_ids: epicIds,
    rules_version: result.versions?.rules ?? null,
    prompt_version: result.versions?.prompt ?? null,
    model: result.model,
    created_at: new Date().toISOString(),
  };
}
