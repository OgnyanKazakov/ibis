import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, test, vi } from "vitest";
import type { Backlog } from "../api/types";
import { FakeApi, SAMPLE } from "../test/fakeApi";
import { renderApp } from "../test/render";

function openTickets(backlog: Backlog = structuredClone(SAMPLE)) {
  const fake = new FakeApi().install();
  const draft = fake.addDraft({ step: "tickets", backlog });
  renderApp(`/drafts/${draft.id}`, fake);
  return { fake, draft };
}

const ticketIdsIn = (epicId: string) =>
  within(screen.getByRole("region", { name: `Epic ${epicId}` }))
    .queryAllByRole("group", { name: /^Ticket / })
    .map((g) => g.getAttribute("aria-label")!.replace("Ticket ", ""));

describe("Tickets step", () => {
  test("move a ticket to another epic keeps its ID, fields and sub-tasks", async () => {
    const { fake, draft } = openTickets();
    await screen.findByRole("heading", { name: "3. Review the tickets" });
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Move E1-T1 to epic" }), "E3");
    expect(ticketIdsIn("E1")).toEqual(["E1-T2"]);
    expect(ticketIdsIn("E3")).toEqual(["E3-T1", "E3-T2", "E1-T1"]);
    const moved = screen.getByRole("group", { name: "Ticket E1-T1" });
    expect(within(moved).getByDisplayValue("Capture a receipt photo with the camera").id).toBe("field-E1-T1-summary");
    expect(within(moved).getAllByRole("group", { name: /^Sub-task / })).toHaveLength(2);
    await waitFor(() =>
      expect(fake.drafts.get(draft.id)!.backlog!.epics[2]!.tickets.map((t) => t.local_id)).toEqual(["E3-T1", "E3-T2", "E1-T1"]),
    );
  });

  test("deleting a ticket others depend on reports the removed dependencies", async () => {
    openTickets();
    await userEvent.click(await screen.findByRole("button", { name: "Delete E1-T1" }));
    expect(await screen.findByText("Deleted E1-T1. Removed 2 dependencies on it from other tickets.")).toBeTruthy();
    expect(screen.queryByRole("group", { name: "Ticket E1-T1" })).toBeNull();
    const e2t2 = screen.getByRole("group", { name: "Ticket E2-T2" });
    expect(within(e2t2).getByText("Depends on (1)")).toBeTruthy();
  });

  test("a failed epic shows its error and only that epic is retried", async () => {
    const fake = new FakeApi().install();
    fake.failEpics.add("E2");
    const epicsOnly = { ...structuredClone(SAMPLE), epics: SAMPLE.epics.map((e) => ({ ...structuredClone(e), tickets: [] })) };
    const draft = fake.addDraft({ step: "epics", backlog: epicsOnly });
    renderApp(`/drafts/${draft.id}`, fake);
    await userEvent.click(await screen.findByRole("button", { name: "Generate tickets (3 epics)" }));
    expect(await screen.findByText(/Ticket generation failed for E2/)).toBeTruthy();
    expect(ticketIdsIn("E2")).toEqual([]);
    const e1Before = ticketIdsIn("E1");

    fake.failEpics.clear();
    await userEvent.click(screen.getByRole("button", { name: "Retry E2" }));
    await waitFor(() => expect(ticketIdsIn("E2")).toEqual(["E2-T1", "E2-T2"]));
    const retry = fake.callsTo("POST /api/propose/tickets")[1]!.body as { epic_ids: string[] };
    expect(retry.epic_ids).toEqual(["E2"]);
    expect(ticketIdsIn("E1")).toEqual(e1Before);
    expect(screen.queryByText(/Ticket generation failed for E2/)).toBeNull();
  });

  test("regenerating an epic with tickets asks first", async () => {
    const { fake } = openTickets();
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    await userEvent.click(await screen.findByRole("button", { name: "Regenerate E1" }));
    expect(confirm).toHaveBeenCalledWith("Replace the 2 tickets of E1 with newly generated ones?");
    expect(fake.callsTo("POST /api/propose/tickets")).toHaveLength(0);
  });

  test("an empty summary blocks the dry-run and is listed", async () => {
    openTickets();
    const summary = await screen.findByDisplayValue("Queue expense submissions while offline");
    await userEvent.clear(summary);
    expect((screen.getByRole("button", { name: "Continue to dry-run" }) as HTMLButtonElement).disabled).toBe(true);
    expect((screen.getByRole("button", { name: "4. Dry-run" }) as HTMLButtonElement).disabled).toBe(true);
    const problems = screen.getByRole("region", { name: "Problems to fix" });
    expect(within(problems).getByRole("button", { name: "Ticket E1-T2 has an empty summary" })).toBeTruthy();
    await userEvent.type(summary, "Queue offline");
    expect((screen.getByRole("button", { name: "Continue to dry-run" }) as HTMLButtonElement).disabled).toBe(false);
  });

  test("open questions stay visible", async () => {
    openTickets();
    expect(await screen.findByRole("heading", { name: "Open questions (3)" })).toBeTruthy();
  });

  test("add a ticket and a sub-task, edit fields and dependencies", async () => {
    const { fake, draft } = openTickets();
    await userEvent.click(await screen.findByRole("button", { name: "Add ticket to E2" }));
    const added = screen.getByRole("group", { name: "Ticket E2-T3" });
    await userEvent.type(within(added).getByRole("textbox", { name: /^Summary/ }), "Show OCR confidence");
    await userEvent.type(within(added).getByRole("textbox", { name: /Acceptance criteria/ }), "Confidence shown");
    await userEvent.selectOptions(within(added).getByRole("combobox", { name: "Type" }), "Task");
    await userEvent.selectOptions(within(added).getByRole("combobox", { name: "Points" }), "3");
    await userEvent.type(within(added).getByRole("textbox", { name: /Labels/ }), "ocr, ui");
    await userEvent.click(within(added).getByText("Depends on (0)"));
    await userEvent.click(within(added).getByRole("checkbox", { name: /^E2-T1:/ }));
    await userEvent.click(within(added).getByRole("button", { name: "Add sub-task to E2-T3" }));
    await userEvent.type(within(added).getAllByRole("textbox", { name: /^Summary/ })[1]!, "Add confidence badge");
    await waitFor(() => {
      const t = fake.drafts.get(draft.id)!.backlog!.epics[1]!.tickets[2]!;
      expect(t).toMatchObject({
        local_id: "E2-T3",
        type: "Task",
        summary: "Show OCR confidence",
        acceptance_criteria: ["Confidence shown"],
        estimate_points: 3,
        labels: ["ocr", "ui"],
        depends_on: ["E2-T1"],
        subtasks: [{ local_id: "E2-T3-S1", summary: "Add confidence badge", description: "" }],
      });
    });
  });
});
