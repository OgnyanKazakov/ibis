import { describe, expect, test } from "vitest";
import { SAMPLE } from "../test/fakeApi";
import type { Backlog } from "../api/types";
import {
  addEpic,
  addSubtask,
  addTicket,
  allIds,
  counts,
  deleteEpic,
  deleteSubtask,
  deleteTicket,
  dependencyOptions,
  findTicket,
  fromEpicsProposal,
  moveEpic,
  moveSubtask,
  moveTicket,
  moveTicketToEpic,
  nextEpicId,
  nextSubtaskId,
  nextTicketId,
  problemsFromDetail,
  updateEpic,
  updateSubtask,
  updateTicket,
  validate,
} from "./backlog";

const sample = (): Backlog => structuredClone(SAMPLE);
const ticketIds = (b: Backlog, epicId: string) => b.epics.find((e) => e.local_id === epicId)!.tickets.map((t) => t.local_id);

describe("immutability", () => {
  test("operations never mutate their input", () => {
    const before = sample();
    const frozen = structuredClone(before);
    updateTicket(before, "E1-T1", { summary: "x" });
    moveTicketToEpic(before, "E1-T2", "E3");
    deleteTicket(before, "E1-T1");
    addSubtask(before, "E1-T1");
    expect(before).toEqual(frozen);
  });
});

describe("IDs", () => {
  test("next IDs follow the numbering", () => {
    const b = sample();
    expect(nextEpicId(b)).toBe("E4");
    expect(nextTicketId(b, "E1")).toBe("E1-T3");
    expect(nextSubtaskId(b, "E1-T1")).toBe("E1-T1-S3");
    expect(nextSubtaskId(b, "E1-T2")).toBe("E1-T2-S1");
  });

  test("a moved ticket keeps its ID and a new ticket does not reuse it", () => {
    const moved = moveTicketToEpic(sample(), "E1-T2", "E3");
    expect(ticketIds(moved, "E1")).toEqual(["E1-T1"]);
    expect(ticketIds(moved, "E3")).toEqual(["E3-T1", "E3-T2", "E1-T2"]);
    const added = addTicket(moved, "E1");
    expect(ticketIds(added, "E1")).toEqual(["E1-T1", "E1-T3"]);
    expect(new Set(allIds(added)).size).toBe(allIds(added).length);
  });

  test("a new epic after deleting the last one does not collide", () => {
    const b = addEpic(deleteEpic(sample(), "E3").backlog);
    expect(b.epics.map((e) => e.local_id)).toEqual(["E1", "E2", "E3"]);
    expect(b.epics[2]!.tickets).toEqual([]);
  });
});

describe("editing", () => {
  test("update at all three levels", () => {
    let b = updateEpic(sample(), "E2", { summary: "Renamed", in_scope: ["a"] });
    b = updateTicket(b, "E2-T1", { type: "Task", estimate_points: 8, depends_on: ["E1-T1"] });
    b = updateSubtask(b, "E1-T1-S2", { description: "new" });
    expect(b.epics[1]).toMatchObject({ local_id: "E2", summary: "Renamed", in_scope: ["a"] });
    expect(findTicket(b, "E2-T1")!.ticket).toMatchObject({ type: "Task", estimate_points: 8, depends_on: ["E1-T1"] });
    expect(findTicket(b, "E1-T1")!.ticket.subtasks[1]!.description).toBe("new");
  });

  test("reorder at all three levels, ignoring moves past the ends", () => {
    let b = moveEpic(sample(), "E3", -1);
    expect(b.epics.map((e) => e.local_id)).toEqual(["E1", "E3", "E2"]);
    expect(moveEpic(b, "E1", -1)).toBe(b);
    b = moveTicket(b, "E1-T2", -1);
    expect(ticketIds(b, "E1")).toEqual(["E1-T2", "E1-T1"]);
    b = moveSubtask(b, "E1-T1-S1", 1);
    expect(findTicket(b, "E1-T1")!.ticket.subtasks.map((s) => s.local_id)).toEqual(["E1-T1-S2", "E1-T1-S1"]);
  });

  test("move keeps fields and sub-tasks unchanged", () => {
    const b = moveTicketToEpic(sample(), "E1-T1", "E3");
    expect(findTicket(b, "E1-T1")).toEqual({
      epic: expect.objectContaining({ local_id: "E3" }),
      ticket: findTicket(SAMPLE, "E1-T1")!.ticket,
    });
    expect(moveTicketToEpic(b, "E1-T1", "E3")).toBe(b); // already there
    expect(moveTicketToEpic(b, "E1-T1", "E9")).toBe(b); // no such epic
  });

  test("add and delete sub-tasks", () => {
    let b = addSubtask(sample(), "E2-T1");
    expect(findTicket(b, "E2-T1")!.ticket.subtasks).toEqual([{ local_id: "E2-T1-S1", summary: "", description: "" }]);
    b = deleteSubtask(b, "E2-T1-S1");
    expect(findTicket(b, "E2-T1")!.ticket.subtasks).toEqual([]);
  });
});

describe("deleting cleans up dependencies", () => {
  test("deleting E1-T1 reports the 2 dependencies removed", () => {
    // In the sample, E1-T2 and E2-T2 depend on E1-T1.
    const { backlog, removedDependencies } = deleteTicket(sample(), "E1-T1");
    expect(removedDependencies).toBe(2);
    expect(findTicket(backlog, "E1-T2")!.ticket.depends_on).toEqual([]);
    expect(findTicket(backlog, "E2-T2")!.ticket.depends_on).toEqual(["E2-T1"]);
    expect(findTicket(backlog, "E1-T1")).toBeUndefined();
  });

  test("deleting an epic removes its tickets and their dependencies", () => {
    // E1-T1 depends on E3-T1; E3-T2 depends on E3-T1 (deleted together).
    const { backlog, removedDependencies } = deleteEpic(sample(), "E3");
    expect(removedDependencies).toBe(1);
    expect(findTicket(backlog, "E1-T1")!.ticket.depends_on).toEqual([]);
  });

  test("dependency options exclude the ticket itself", () => {
    const options = dependencyOptions(sample(), "E1-T1").map((o) => o.id);
    expect(options).not.toContain("E1-T1");
    expect(options).toHaveLength(5);
  });
});

describe("validation mirrors the backend schema", () => {
  test("the sample backlog is valid", () => {
    expect(validate(sample())).toEqual([]);
  });

  test("empty and overlong summaries, missing acceptance criteria, empty project key (in document order)", () => {
    let b = updateTicket(sample(), "E1-T2", { summary: "  " });
    b = updateEpic(b, "E2", { summary: "x".repeat(121) });
    b = updateTicket(b, "E3-T1", { acceptance_criteria: [] });
    b = updateSubtask(b, "E1-T1-S1", { summary: "" });
    b = { ...b, project_key: "" };
    expect(validate(b).map((p) => [p.itemId, p.field])).toEqual([
      ["project", "project_key"],
      ["E1-T1-S1", "summary"],
      ["E1-T2", "summary"],
      ["E2", "summary"],
      ["E3-T1", "acceptance_criteria"],
    ]);
    expect(validate(b).find((p) => p.itemId === "E2")!.message).toContain("121 characters (max 120)");
  });

  test("exactly 120 characters is fine", () => {
    expect(validate(updateEpic(sample(), "E1", { summary: "x".repeat(120) }))).toEqual([]);
  });

  test("duplicate IDs from imported JSON", () => {
    const b = sample();
    b.epics[1]!.tickets[0]!.local_id = "E1-T1";
    expect(validate(b)).toContainEqual(expect.objectContaining({ itemId: "E1-T1", field: "local_id" }));
  });

  test("server 422 details map onto items", () => {
    const problems = problemsFromDetail(sample(), [
      { loc: ["body", "backlog", "epics", 0, "tickets", 1, "summary"], msg: "String should have at least 1 character" },
      { loc: ["body", "backlog", "epics", 0, "tickets", 0, "subtasks", 1, "summary"], msg: "too long" },
      { loc: ["body", "backlog", "epics", 2, "summary"], msg: "bad" },
      { loc: ["body", "backlog", "project_key"], msg: "required" },
    ]);
    expect(problems.map((p) => [p.itemId, p.field])).toEqual([
      ["E1-T2", "summary"],
      ["E1-T1-S2", "summary"],
      ["E3", "summary"],
      ["project", "project_key"],
    ]);
    expect(problems[0]!.message).toBe("E1-T2 summary: String should have at least 1 character");
  });
});

test("from an epics proposal and counts", () => {
  const b = fromEpicsProposal({ project_key: "EXP", epics: SAMPLE.epics.map(({ tickets: _, ...e }) => e), open_questions: ["q"], versions: null, model: null });
  expect(b.epics.every((e) => e.tickets.length === 0)).toBe(true);
  expect(counts(sample())).toEqual({ epics: 3, tickets: 6, subtasks: 2, dependencies: 5 });
});
