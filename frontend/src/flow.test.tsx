// The whole TL flow against the in-memory backend (task 7.2):
// paste -> propose epics -> delete one -> generate tickets -> edit + move a
// ticket -> reload -> dry-run -> confirm -> partial run -> resume -> completed.

import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import { FakeApi } from "./test/fakeApi";
import { renderApp } from "./test/render";

test("PRD to created backlog, surviving a reload and a partial run", async () => {
  const fake = new FakeApi().install();
  fake.failAtOrdinal = 6; // Jira rejects one ticket the first time
  const confirm = vi.spyOn(window, "confirm").mockReturnValue(true);
  const user = userEvent.setup();

  // 1. Spec
  const first = renderApp("/", fake);
  await user.click(await screen.findByRole("button", { name: "New draft" }));
  await user.type(await screen.findByRole("textbox", { name: "PRD (markdown or plain text)" }), "# Expense receipts{Enter}Attach receipts.");
  await user.selectOptions(await screen.findByRole("combobox", { name: "Jira project" }), "EXP");
  await user.click(screen.getByRole("button", { name: "Propose epics" }));

  // 2. Epics: delete E3, generate tickets for the other two
  await screen.findByRole("heading", { name: "2. Review the epics" });
  expect(screen.getByRole("heading", { name: "Open questions (3)" })).toBeTruthy();
  await user.click(screen.getByRole("button", { name: "Delete E3" }));
  await user.click(screen.getByRole("button", { name: "Generate tickets (2 epics)" }));

  // 3. Tickets: rename E1-T1, move E2-T1 to E1
  await screen.findByRole("heading", { name: "3. Review the tickets" });
  const summary = document.getElementById("field-E1-T1-summary") as HTMLInputElement;
  await user.clear(summary);
  await user.type(summary, "Capture a receipt photo");
  await user.selectOptions(screen.getByRole("combobox", { name: "Move E2-T1 to epic" }), "E1");
  await waitFor(() => expect(screen.getByRole("status", { name: "" }).textContent).toBe("Saved"));

  // Reload: unmount the page and open the same URL again.
  const draftId = window.location.pathname.split("/").pop()!;
  first.unmount();
  renderApp(`/drafts/${draftId}`, fake);
  await screen.findByRole("heading", { name: "3. Review the tickets" });
  expect((document.getElementById("field-E1-T1-summary") as HTMLInputElement).value).toBe("Capture a receipt photo");
  const e1 = screen.getByRole("region", { name: "Epic E1" });
  expect(within(e1).getByRole("group", { name: "Ticket E2-T1" })).toBeTruthy();
  expect(screen.queryByRole("region", { name: "Epic E3" })).toBeNull();

  // 4. Dry-run and confirm
  await user.click(screen.getByRole("button", { name: "Continue to dry-run" }));
  await screen.findByRole("heading", { name: "4. Dry-run" });
  const create = await screen.findByRole("button", { name: /^Create \d+ issues in EXP$/ });
  await user.click(create);
  expect(confirm).toHaveBeenLastCalledWith(expect.stringMatching(/^Create \d+ issues and \d+ links in Jira project EXP\?/));

  // 5. Results: partial, then resume to completed
  await screen.findByRole("heading", { name: "5. Results" });
  expect(await screen.findByText(/Stopped before the end/)).toBeTruthy();
  await user.click(screen.getByRole("button", { name: "Resume" }));
  expect(await screen.findByText("Completed: every item was created.")).toBeTruthy();
  const links = within(screen.getByRole("table", { name: "Run items" })).getAllByRole("link");
  expect(links.length).toBeGreaterThan(0);
  expect(links.every((a) => (a as HTMLAnchorElement).href.startsWith("https://jira.example/browse/EXP-"))).toBe(true);

  // The run is tied to the draft, and the request sent was the edited backlog.
  const run = [...fake.runs.values()][0]!.view;
  expect(run.draft_id).toBe(draftId);
  const sent = fake.callsTo("POST /api/jira/runs")[0]!.body as { backlog: { epics: { local_id: string; tickets: { local_id: string; summary: string }[] }[] } };
  expect(sent.backlog.epics.map((e) => e.local_id)).toEqual(["E1", "E2"]);
  expect(sent.backlog.epics[0]!.tickets.map((t) => t.local_id)).toContain("E2-T1");
  expect(sent.backlog.epics[0]!.tickets[0]!.summary).toBe("Capture a receipt photo");
});
