import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, test, vi } from "vitest";
import type { Backlog } from "../api/types";
import { FakeApi, SAMPLE } from "../test/fakeApi";
import { renderApp } from "../test/render";

function openPlan(backlog: Backlog = structuredClone(SAMPLE), fake = new FakeApi().install()) {
  const draft = fake.addDraft({ step: "plan", backlog });
  const view = renderApp(`/drafts/${draft.id}`, fake);
  return { draft, ...view }; // view.fake is the fake passed in
}

const summaryValue = (term: string) => {
  const dl = screen.getByLabelText("Plan summary");
  const dt = within(dl).getByText(term);
  return dt.nextElementSibling!.textContent;
};

describe("Dry-run step", () => {
  test("shows counts, issue types and every planned request", async () => {
    openPlan();
    await screen.findByLabelText("Plan summary");
    expect(["Epics", "Tickets", "Sub-tasks", "Links"].map(summaryValue)).toEqual(["3", "6", "2", "5"]);
    expect(summaryValue("Jira issue types needed")).toBe("Epic, Story, Spike, Task, Sub-task");
    const steps = within(screen.getByRole("list", { name: "Planned requests" })).getAllByRole("listitem");
    expect(steps).toHaveLength(16);
    expect(steps[11]!.textContent).toContain("E3-T1 blocks E1-T1");
    await userEvent.click(within(steps[0]!).getByText(/POST \/rest\/api\/2\/issue/));
    expect(within(steps[0]!).getByText(/"summary": "Capture receipts in the mobile app"/)).toBeTruthy();
  });

  test("skipped dependencies are listed with their reason", async () => {
    const backlog = structuredClone(SAMPLE);
    backlog.epics[0]!.tickets[0]!.depends_on.push("E9-T9");
    openPlan(backlog);
    expect(await screen.findByText("E1-T1 depends on E9-T9: no such ticket in the backlog")).toBeTruthy();
  });

  test("no run starts until the confirmation naming the project and count is accepted", async () => {
    const { fake } = openPlan();
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    await userEvent.click(await screen.findByRole("button", { name: "Create 11 issues in EXP" }));
    expect(confirm.mock.calls[0]![0]).toMatch(/^Create 11 issues and 5 links in Jira project EXP\?/);
    expect(fake.callsTo("POST /api/jira/runs")).toHaveLength(0);
  });

  test("a backend 422 is listed with a way back", async () => {
    const fake = new FakeApi().install();
    fake.respondOnce("POST /api/jira/plan", 422, {
      detail: [{ loc: ["body", "backlog", "epics", 0, "tickets", 1, "summary"], msg: "String should have at most 120 characters" }],
    });
    openPlan(structuredClone(SAMPLE), fake);
    expect(await screen.findByText("E1-T2 summary: String should have at most 120 characters")).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Back to tickets" }));
    expect(await screen.findByRole("heading", { name: "3. Review the tickets" })).toBeTruthy();
  });

  test("without Jira, creating is disabled with a notice", async () => {
    const fake = new FakeApi().install();
    fake.health.jira_flavor = null;
    openPlan(structuredClone(SAMPLE), fake);
    expect(await screen.findByText(/backlog cannot be created from here/)).toBeTruthy();
    expect((screen.getByRole("button", { name: "Create 11 issues in EXP" }) as HTMLButtonElement).disabled).toBe(true);
  });
});

describe("Results step", () => {
  async function create(fake?: FakeApi) {
    const opened = openPlan(structuredClone(SAMPLE), fake);
    vi.spyOn(window, "confirm").mockReturnValue(true);
    await userEvent.click(await screen.findByRole("button", { name: "Create 11 issues in EXP" }));
    await screen.findByRole("heading", { name: "5. Results" });
    return opened;
  }

  test("a run shows progress, then completed with Jira links", async () => {
    const { fake, draft } = await create();
    expect(fake.callsTo("POST /api/jira/runs")[0]!.body).toMatchObject({ draft_id: draft.id, background: true });
    expect(await screen.findByText("Completed: every item was created.")).toBeTruthy();
    expect(screen.getByText("Created 16 of 16 items")).toBeTruthy();
    const link = screen.getByRole("link", { name: "EXP-1" }) as HTMLAnchorElement;
    expect(link.href).toBe("https://jira.example/browse/EXP-1");
    expect(fake.callsTo(`GET /api/jira/runs/${[...fake.runs.keys()][0]}`).length).toBeGreaterThan(1);
  });

  test("a partial run shows the error and Resume completes it", async () => {
    const fake = new FakeApi().install();
    fake.failAtOrdinal = 5;
    await create(fake);
    expect(await screen.findByText(/Stopped before the end/)).toBeTruthy();
    expect(screen.getAllByText(/Simulated failure/).length).toBeGreaterThan(0);
    await userEvent.click(screen.getByRole("button", { name: "Resume" }));
    expect(await screen.findByText("Completed: every item was created.")).toBeTruthy();
    expect(fake.callsTo(`POST /api/jira/runs/${[...fake.runs.keys()][0]}/resume`)[0]!.body).toEqual({ background: true, use_current_mapping: false });
  });

  test("after a run the backlog is locked and can be copied into a new draft", async () => {
    const { fake, draft } = await create();
    await screen.findByText("Completed: every item was created.");
    for (const name of ["1. Spec", "2. Epics", "3. Tickets", "4. Dry-run"]) {
      expect((screen.getByRole("button", { name }) as HTMLButtonElement).disabled).toBe(true);
    }
    await userEvent.click(screen.getByRole("button", { name: "Copy into a new draft" }));
    expect(await screen.findByRole("heading", { name: "3. Review the tickets" })).toBeTruthy();
    const copy = [...fake.drafts.values()].find((d) => d.id !== draft.id)!;
    expect(window.location.pathname).toBe(`/drafts/${copy.id}`);
    expect(copy.title).toBe(`Copy of ${draft.title}`);
    expect(copy.backlog).toEqual(SAMPLE);
  });

  test("reloading during a run reopens Results and keeps polling the same run", async () => {
    const fake = new FakeApi().install();
    const { draft, unmount } = await create(fake);
    const runId = [...fake.runs.keys()][0]!;
    fake.runs.get(runId)!.perPoll = 1; // slow it down
    await waitFor(() => expect(fake.drafts.get(draft.id)!.step).toBe("results"));
    unmount(); // the page goes away mid-run
    expect(fake.runs.get(runId)!.view.status).not.toBe("completed");

    renderApp(`/drafts/${draft.id}`, fake); // reload
    expect(await screen.findByRole("heading", { name: "5. Results" })).toBeTruthy();
    expect(await screen.findByText("Completed: every item was created.", {}, { timeout: 3000 })).toBeTruthy();
    expect(fake.runs.size).toBe(1);
    const polledIds = new Set(fake.calls.filter((c) => c.path.startsWith("/api/jira/runs/")).map((c) => c.path));
    expect(polledIds).toEqual(new Set([`/api/jira/runs/${runId}`]));
  });
});
