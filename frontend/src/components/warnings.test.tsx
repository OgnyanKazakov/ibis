import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, test, vi } from "vitest";
import type { Backlog, ReviewChecksContent } from "../api/types";
import { FakeApi, SAMPLE } from "../test/fakeApi";
import { renderApp } from "../test/render";

const warnings = () => screen.getByRole("region", { name: /^Review warnings/ });

function open(step: "tickets" | "plan", backlog: Backlog = structuredClone(SAMPLE), fake = new FakeApi().install()) {
  const draft = fake.addDraft({ step, backlog });
  renderApp(`/drafts/${draft.id}`, fake);
  return { fake, draft };
}

describe("warnings while reviewing", () => {
  test("a duplicate appears while editing and disappears when undone", async () => {
    open("tickets");
    expect(await screen.findByRole("region", { name: "Review warnings (0)" })).toBeTruthy();
    expect(within(warnings()).getByText(/^No warnings/)).toBeTruthy();

    const summary = document.getElementById("field-E3-T1-summary") as HTMLInputElement;
    await userEvent.clear(summary);
    await userEvent.type(summary, "Queue expense submissions while offline");
    expect(await screen.findByText("Duplicate tickets: E1-T2 and E3-T1 have the same summary")).toBeTruthy();
    expect(screen.getByRole("region", { name: "Review warnings (1)" })).toBeTruthy();

    await userEvent.clear(summary);
    await userEvent.type(summary, "Create receipt storage with 7-year retention");
    await waitFor(() => expect(screen.queryByText(/Duplicate tickets/)).toBeNull());
  });

  test("warnings are separate from blocking problems and do not block the dry-run", async () => {
    const backlog = structuredClone(SAMPLE);
    backlog.epics[0]!.tickets[0]!.depends_on = ["E9-T9"];
    open("tickets", backlog);
    expect(await screen.findByText("E1-T1 depends on E9-T9, which is not in the backlog")).toBeTruthy();
    expect(screen.queryByRole("region", { name: "Problems to fix" })).toBeNull();
    expect((screen.getByRole("button", { name: "Continue to dry-run" }) as HTMLButtonElement).disabled).toBe(false);
  });

  test("Go to jumps to the item, opening collapsed epic details", async () => {
    const backlog = structuredClone(SAMPLE);
    backlog.epics[2]!.summary = backlog.epics[0]!.summary;
    open("tickets", backlog);
    await screen.findByText("Duplicate epics: E1 and E3 have the same summary");
    await userEvent.click(screen.getByRole("button", { name: "Go to E1" }));
    const field = document.getElementById("field-E1-summary") as HTMLInputElement;
    expect(document.activeElement).toBe(field);
    expect(field.closest("details")!.open).toBe(true);
  });

  test("the oversized-epic warning follows the limit in Settings", async () => {
    const fake = new FakeApi().install();
    fake.saveSettingElsewhere("review_checks", { max_tickets_per_epic: 1, near_duplicate_similarity: 0.85 } as ReviewChecksContent);
    open("tickets", structuredClone(SAMPLE), fake);
    expect(await screen.findByText("Epic E1 has 2 tickets, more than the limit of 1")).toBeTruthy();
    expect(screen.getByRole("region", { name: "Review warnings (3)" })).toBeTruthy();
  });

  test("defaults are used when the review checks can't be loaded", async () => {
    const fake = new FakeApi().install();
    fake.respondOnce("GET /api/settings/review_checks", 500, { error: "internal_error", request_id: "x" });
    open("tickets", structuredClone(SAMPLE), fake);
    expect(await screen.findByText(/using the defaults/)).toBeTruthy();
  });
});

describe("Dry-run with warnings", () => {
  test("Create stays enabled and the confirmation names the warning count", async () => {
    const backlog = structuredClone(SAMPLE);
    backlog.epics[0]!.tickets[0]!.depends_on = ["E9-T9"];
    backlog.epics[2]!.tickets[1]!.summary = backlog.epics[2]!.tickets[0]!.summary;
    const { fake } = open("plan", backlog);
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    expect(await screen.findByRole("region", { name: "Review warnings (2)" })).toBeTruthy();
    const create = screen.getByRole("button", { name: /^Create \d+ issues in EXP$/ }) as HTMLButtonElement;
    expect(create.disabled).toBe(false);
    await userEvent.click(create);
    expect(confirm.mock.calls[0]![0]).toMatch(/^Create 11 issues and 4 links in Jira project EXP\? There are 2 open review warnings\./);
    expect(fake.callsTo("POST /api/jira/runs")).toHaveLength(0);
  });

  test("no warning note when there are none", async () => {
    open("plan");
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    await userEvent.click(await screen.findByRole("button", { name: "Create 11 issues in EXP" }));
    expect(confirm.mock.calls[0]![0]).not.toContain("warning");
  });
});

describe("Review checks tab", () => {
  test("lowering the limit saves a new version", async () => {
    const fake = new FakeApi().install();
    renderApp("/settings/review_checks", fake);
    const limit = (await screen.findByRole("spinbutton", { name: "Maximum tickets per epic" })) as HTMLInputElement;
    expect(limit.value).toBe("12");
    await userEvent.clear(limit);
    await userEvent.type(limit, "8");
    await userEvent.type(screen.getByRole("textbox", { name: "Your name" }), "Dana");
    await userEvent.click(screen.getByRole("button", { name: "Save as version 2" }));
    await screen.findByText(/Saved as version 2/);
    expect(fake.active("review_checks").content).toEqual({ max_tickets_per_epic: 8, near_duplicate_similarity: 0.85 });
  });

  test("an out-of-range value shows the named problem", async () => {
    renderApp("/settings/review_checks", new FakeApi().install());
    const similarity = (await screen.findByRole("spinbutton", { name: "Near-duplicate similarity" })) as HTMLInputElement;
    await userEvent.clear(similarity);
    await userEvent.type(similarity, "0.2");
    await userEvent.type(screen.getByRole("textbox", { name: "Your name" }), "Dana");
    await userEvent.click(screen.getByRole("button", { name: "Save as version 2" }));
    expect(await screen.findByText("near_duplicate_similarity: Input should be between 0.5 and 1.0")).toBeTruthy();
  });
});
