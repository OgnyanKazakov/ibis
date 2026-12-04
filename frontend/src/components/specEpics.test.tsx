import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, test, vi } from "vitest";
import type { Backlog } from "../api/types";
import { FakeApi, SAMPLE } from "../test/fakeApi";
import { appReady, renderApp } from "../test/render";

const epicsOnly = (): Backlog => ({ ...structuredClone(SAMPLE), epics: SAMPLE.epics.map((e) => ({ ...structuredClone(e), tickets: [] })) });

describe("Spec step", () => {
  test("without Jira the project key is typed and a notice explains why", async () => {
    const fake = new FakeApi().install();
    fake.health.jira_flavor = null;
    const draft = fake.addDraft({ spec_text: "", project_key: "" });
    renderApp(`/drafts/${draft.id}`, fake);
    await appReady();
    expect(await screen.findByText(/Jira creation is not configured on this server/)).toBeTruthy();
    const key = screen.getByRole("textbox", { name: "Jira project key" });
    const propose = screen.getByRole("button", { name: "Propose epics" }) as HTMLButtonElement;
    expect(propose.disabled).toBe(true);
    await userEvent.type(screen.getByRole("textbox", { name: "PRD (markdown or plain text)" }), "# Receipts");
    await userEvent.type(key, "lm");
    expect((key as HTMLInputElement).value).toBe("LM");
    expect(propose.disabled).toBe(false);
    expect(fake.callsTo("GET /api/jira/projects")).toHaveLength(0);
  });

  test("with Jira the project is chosen from the list, then epics are proposed", async () => {
    const fake = new FakeApi().install();
    const draft = fake.addDraft({ spec_text: "# Expense receipts\nBody", project_key: "" });
    renderApp(`/drafts/${draft.id}`, fake);
    const select = await screen.findByRole("combobox", { name: "Jira project" });
    await userEvent.selectOptions(select, "EXP");
    await userEvent.type(screen.getByRole("textbox", { name: "Extra instructions (optional)" }), "mobile only");
    await userEvent.click(screen.getByRole("button", { name: "Propose epics" }));

    expect(await screen.findByRole("heading", { name: "2. Review the epics" })).toBeTruthy();
    expect(fake.callsTo("POST /api/propose/epics")[0]!.body).toEqual({
      spec_text: "# Expense receipts\nBody",
      project_key: "EXP",
      extra_instructions: "mobile only",
      draft_id: draft.id,
    });
    expect(screen.getAllByRole("group", { name: /^Epic E\d$/ })).toHaveLength(3);
    expect(screen.getByRole("heading", { name: "Open questions (3)" })).toBeTruthy();
    await waitFor(() => expect(fake.drafts.get(draft.id)!.step).toBe("epics"));
    expect(fake.drafts.get(draft.id)!.backlog!.epics).toHaveLength(3);
  });

  test("a PRD too large for the context shows both numbers", async () => {
    const fake = new FakeApi().install();
    fake.respondOnce("POST /api/propose/epics", 413, {
      error: "context_window_exceeded",
      message: "too big",
      estimated_tokens: 40000,
      output_budget: 8192,
      limit: 32768,
    });
    const draft = fake.addDraft({ spec_text: "# Huge", project_key: "EXP" });
    renderApp(`/drafts/${draft.id}`, fake);
    await userEvent.click(await screen.findByRole("button", { name: "Propose epics" }));
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("The PRD is too large for the model's context window.");
    expect(alert.textContent).toContain("40,000 tokens");
    expect(alert.textContent).toContain("32,768 tokens");
  });

  test("proposing again over existing epics asks first", async () => {
    const fake = new FakeApi().install();
    const draft = fake.addDraft({ step: "spec", backlog: epicsOnly() });
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    renderApp(`/drafts/${draft.id}`, fake);
    await userEvent.click(await screen.findByRole("button", { name: "Propose epics" }));
    expect(confirm).toHaveBeenCalledWith("Proposing again replaces the current epics and tickets. Continue?");
    expect(fake.callsTo("POST /api/propose/epics")).toHaveLength(0);
  });
});

describe("Epics step", () => {
  function openEpics() {
    const fake = new FakeApi().install();
    const draft = fake.addDraft({ step: "epics", backlog: epicsOnly() });
    renderApp(`/drafts/${draft.id}`, fake);
    return { fake, draft };
  }

  test("a deleted epic is left out of the ticket request", async () => {
    const { fake } = openEpics();
    await userEvent.click(await screen.findByRole("button", { name: "Delete E3" }));
    expect(screen.queryByRole("group", { name: "Epic E3" })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Generate tickets (2 epics)" }));
    expect(await screen.findByRole("heading", { name: "3. Review the tickets" })).toBeTruthy();
    const request = fake.callsTo("POST /api/propose/tickets")[0]!.body as { backlog: Backlog; epic_ids: string[] };
    expect(request.backlog.epics.map((e) => e.local_id)).toEqual(["E1", "E2"]);
    expect(request.epic_ids).toEqual(["E1", "E2"]);
  });

  test("edits, additions and reordering are sent with the request", async () => {
    const { fake } = openEpics();
    const summary = (await screen.findByDisplayValue("Pre-fill expense fields from the receipt")) as HTMLInputElement;
    await userEvent.clear(summary);
    await userEvent.type(summary, "Read receipts with OCR");
    await userEvent.click(screen.getByRole("button", { name: "Move E2 up" }));
    await userEvent.click(screen.getByRole("button", { name: "Add epic" }));
    const e4 = screen.getByRole("group", { name: "Epic E4" });
    await userEvent.type(within(e4).getByRole("textbox", { name: /Summary/ }), "Report on receipts");
    await userEvent.type(within(e4).getByRole("textbox", { name: /In scope/ }), "CSV export{Enter}Filters");
    await userEvent.click(screen.getByRole("button", { name: "Generate tickets (4 epics)" }));
    await screen.findByRole("heading", { name: "3. Review the tickets" });
    const sent = (fake.callsTo("POST /api/propose/tickets")[0]!.body as { backlog: Backlog }).backlog.epics;
    expect(sent.map((e) => [e.local_id, e.summary])).toEqual([
      ["E2", "Read receipts with OCR"],
      ["E1", "Capture receipts in the mobile app"],
      ["E3", "Store receipts securely and expose them to approvers"],
      ["E4", "Report on receipts"],
    ]);
    expect(sent[3]!.in_scope).toEqual(["CSV export", "Filters"]);
  });

  test("an empty epic summary blocks generation and is listed", async () => {
    openEpics();
    const summary = await screen.findByDisplayValue("Capture receipts in the mobile app");
    await userEvent.clear(summary);
    expect((screen.getByRole("button", { name: /Generate tickets/ }) as HTMLButtonElement).disabled).toBe(true);
    const problems = screen.getByRole("region", { name: "Problems to fix" });
    await userEvent.click(within(problems).getByRole("button", { name: "Epic E1 has an empty summary" }));
    expect(document.activeElement).toBe(summary);
    expect(summary.getAttribute("aria-invalid")).toBe("true");
  });
});
