// Guards the hand-written types against drift from the backend models, using
// the backend's own fixture (backend/tests/fixtures/sample_backlog.json):
// - compile time: the fixture must provide every field the types require
// - run time: the fixture may not carry fields the types do not know, and
//   its enum values must be within the declared unions.

import { describe, expect, test } from "vitest";
import fixture from "../../../backend/tests/fixtures/sample_backlog.json";
import { NETWORK_DISABLED } from "../test/setup";
import { api, ApiError, NetworkError } from "./client";
import { FakeApi } from "../test/fakeApi";
import {
  ESTIMATE_POINTS,
  TICKET_TYPES,
  type Backlog,
  type Epic,
  type Subtask,
  type Ticket,
} from "./types";

// JSON imports widen literals ("Story" -> string), so compare against a widened Backlog.
type Widen<T> = T extends string
  ? string
  : T extends number
    ? number
    : T extends (infer U)[]
      ? Widen<U>[]
      : T extends object
        ? { [K in keyof T]: Widen<T[K]> }
        : T;
const widened: Widen<Backlog> = fixture; // fails to compile if the fixture lacks a required field

const keys = {
  backlog: ["project_key", "epics", "open_questions"] satisfies (keyof Backlog)[],
  epic: ["local_id", "summary", "goal", "in_scope", "out_of_scope", "acceptance_criteria", "tickets"] satisfies (keyof Epic)[],
  ticket: [
    "local_id",
    "type",
    "summary",
    "description",
    "acceptance_criteria",
    "estimate_points",
    "labels",
    "depends_on",
    "subtasks",
  ] satisfies (keyof Ticket)[],
  subtask: ["local_id", "summary", "description"] satisfies (keyof Subtask)[],
};

describe("types match the backend fixture", () => {
  const unknownKeys = (obj: object, known: string[]) => Object.keys(obj).filter((k) => !known.includes(k));

  test("no unknown fields at any level", () => {
    expect(unknownKeys(fixture, keys.backlog)).toEqual([]);
    for (const epic of fixture.epics) {
      expect(unknownKeys(epic, keys.epic)).toEqual([]);
      for (const ticket of epic.tickets) {
        expect(unknownKeys(ticket, keys.ticket)).toEqual([]);
        for (const sub of ticket.subtasks) expect(unknownKeys(sub, keys.subtask)).toEqual([]);
      }
    }
  });

  test("enum values are within the declared unions", () => {
    for (const ticket of widened.epics.flatMap((e) => e.tickets)) {
      expect(TICKET_TYPES).toContain(ticket.type);
      if (ticket.estimate_points !== null) expect(ESTIMATE_POINTS).toContain(ticket.estimate_points);
    }
  });
});

describe("network", () => {
  test("an unfaked fetch fails", async () => {
    const error = await api.health().catch((e: unknown) => e);
    expect(error).toBeInstanceOf(NetworkError);
    expect(String((error as NetworkError).cause)).toContain(NETWORK_DISABLED);
  });

  test("the fake API answers and errors become ApiError", async () => {
    new FakeApi().install();
    expect((await api.health()).status).toBe("ok");
    const error = await api.getDraft("nope").catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).status).toBe(404);
    expect((error as ApiError).body).toMatchObject({ error: "draft_not_found" });
  });
});
