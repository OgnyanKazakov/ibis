import { describe, expect, test } from "vitest";
import type { Backlog } from "../api/types";
import { SAMPLE } from "../test/fakeApi";
import { addTicket, updateEpic, updateTicket, updateSubtask, addSubtask } from "./backlog";
import { DEFAULT_REVIEW_CHECKS, reviewWarnings, similarity } from "./warnings";

const sample = (): Backlog => structuredClone(SAMPLE);
const kinds = (b: Backlog, checks = DEFAULT_REVIEW_CHECKS) => reviewWarnings(b, checks).map((w) => w.kind);

test("the sample backlog has no warnings", () => {
  expect(reviewWarnings(sample())).toEqual([]);
});

describe("epic size", () => {
  test("oversized epic names both numbers", () => {
    let b = sample();
    for (let i = 0; i < 12; i++) b = addTicket(b, "E2");
    b = b.epics[1]!.tickets.reduce((acc, t, i) => updateTicket(acc, t.local_id, { summary: `Distinct work item number ${i} ${"x".repeat(i)}` }), b);
    const w = reviewWarnings(b).find((x) => x.kind === "epic_too_big")!;
    expect(w.message).toBe("Epic E2 has 14 tickets, more than the limit of 12");
    expect(w.itemIds).toEqual(["E2"]);
  });

  test("the limit comes from the review checks", () => {
    expect(kinds(sample(), { ...DEFAULT_REVIEW_CHECKS, max_tickets_per_epic: 1 })).toEqual(["epic_too_big", "epic_too_big", "epic_too_big"]);
  });

  test("empty epic only once some epic has tickets", () => {
    const b = sample();
    b.epics[1]!.tickets = [];
    expect(reviewWarnings(b).filter((w) => w.kind === "epic_empty").map((w) => w.message)).toEqual(["Epic E2 has no tickets"]);
    const none = sample();
    none.epics.forEach((e) => (e.tickets = []));
    expect(kinds(none)).toEqual([]);
  });
});

describe("duplicates", () => {
  test("duplicate tickets in different epics, ignoring case and punctuation", () => {
    let b = updateTicket(sample(), "E1-T2", { summary: "Export receipts as CSV" });
    b = updateTicket(b, "E3-T1", { summary: "export receipts as CSV." });
    expect(reviewWarnings(b)).toEqual([
      { kind: "duplicate", message: "Duplicate tickets: E1-T2 and E3-T1 have the same summary", itemIds: ["E1-T2", "E3-T1"] },
    ]);
  });

  test("near-duplicate tickets above the threshold", () => {
    let b = addTicket(sample(), "E2");
    b = updateTicket(b, "E2-T3", { summary: "Capture receipt photos with the camera" });
    const [w] = reviewWarnings(b);
    expect(w).toMatchObject({ kind: "near_duplicate", itemIds: ["E1-T1", "E2-T3"] });
    expect(w!.message).toMatch(/^Near-duplicate tickets: E1-T1 and E2-T3 \(9\d% similar\)$/);
    expect(kinds(b, { ...DEFAULT_REVIEW_CHECKS, near_duplicate_similarity: 0.95 })).toEqual([]);
  });

  test("different summaries produce nothing", () => {
    expect(similarity("Capture a receipt photo", "Store receipts securely")).toBeLessThan(0.85);
    let b = addTicket(sample(), "E2");
    b = updateTicket(b, "E2-T3", { summary: "Store receipts securely" });
    expect(kinds(b)).toEqual([]);
  });

  test("epics and sub-tasks of one ticket are compared, one warning per pair", () => {
    let b = updateEpic(sample(), "E3", { summary: "Capture receipts in the mobile app!" });
    b = addSubtask(b, "E1-T1");
    b = updateSubtask(b, "E1-T1-S3", { summary: "Add camera permission handling" });
    expect(reviewWarnings(b).map((w) => w.message)).toEqual([
      "Duplicate epics: E1 and E3 have the same summary",
      "Duplicate sub-tasks of E1-T1: E1-T1-S1 and E1-T1-S3 have the same summary",
    ]);
  });

  test("empty summaries are left to the blocking checks", () => {
    let b = updateTicket(sample(), "E1-T1", { summary: "" });
    b = updateTicket(b, "E1-T2", { summary: "" });
    expect(kinds(b)).toEqual([]);
  });
});

describe("dependencies", () => {
  test("missing dependency", () => {
    const b = updateTicket(sample(), "E1-T1", { depends_on: ["E9-T9"] });
    expect(reviewWarnings(b)).toEqual([
      { kind: "missing_dependency", message: "E1-T1 depends on E9-T9, which is not in the backlog", itemIds: ["E1-T1"] },
    ]);
  });

  test("cycle spelled out from its first ticket in backlog order, reported once", () => {
    let b = updateTicket(sample(), "E1-T1", { depends_on: ["E1-T2"] });
    b = updateTicket(b, "E1-T2", { depends_on: ["E2-T1"] });
    b = updateTicket(b, "E2-T1", { depends_on: ["E1-T1"] });
    const cycles = reviewWarnings(b).filter((w) => w.kind === "cycle");
    expect(cycles.map((w) => w.message)).toEqual(["Dependency cycle: E1-T1 → E1-T2 → E2-T1 → E1-T1"]);
    expect(cycles[0]!.itemIds).toEqual(["E1-T1", "E1-T2", "E2-T1"]);
  });

  test("a cycle found from a later ticket is still rotated to the earliest", () => {
    let b = updateTicket(sample(), "E1-T1", { depends_on: [] });
    b = updateTicket(b, "E3-T2", { depends_on: ["E2-T2"] });
    b = updateTicket(b, "E2-T2", { depends_on: ["E3-T2"] });
    expect(reviewWarnings(b).filter((w) => w.kind === "cycle").map((w) => w.message)).toEqual([
      "Dependency cycle: E2-T2 → E3-T2 → E2-T2",
    ]);
  });

  test("self-dependency is a one-ticket cycle", () => {
    const b = updateTicket(sample(), "E3-T1", { depends_on: ["E3-T1"] });
    expect(reviewWarnings(b).map((w) => w.message)).toEqual(["Dependency cycle: E3-T1 → E3-T1"]);
  });
});
