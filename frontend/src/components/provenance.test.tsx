import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, test, vi } from "vitest";
import type { DraftProposal } from "../api/types";
import { provenanceText } from "../model/provenance";
import { FakeApi, SAMPLE } from "../test/fakeApi";
import { renderApp } from "../test/render";

const record = (pass: "epics" | "tickets", epic_ids: string[], rules: number, prompt: number, model = "qwen"): DraftProposal => ({
  id: Math.random().toString(16),
  pass,
  epic_ids,
  rules_version: rules,
  prompt_version: prompt,
  model,
  created_at: "2026-12-02T10:00:00Z",
});

describe("provenance text", () => {
  test("single versions", () => {
    // newest first, as the backend returns them
    const records = [record("tickets", ["E1", "E2", "E3"], 4, 5), record("epics", [], 4, 2)];
    expect(provenanceText(records)).toBe("Generated with rules v4 · epics prompt v2 · tickets prompt v5 · model qwen");
  });

  test("mixed tickets prompt versions after regenerating one epic", () => {
    const records = [record("tickets", ["E2"], 4, 6), record("tickets", ["E1", "E2", "E3"], 4, 5), record("epics", [], 4, 2)];
    expect(provenanceText(records)).toBe(
      "Generated with rules v4 · epics prompt v2 · tickets prompt versions differ between epics (v5, v6) · model qwen",
    );
  });

  test("records before the latest epics proposal are ignored", () => {
    const records = [record("epics", [], 5, 3), record("tickets", ["E1"], 4, 5), record("epics", [], 4, 2)];
    expect(provenanceText(records)).toBe("Generated with rules v5 · epics prompt v3 · model qwen");
  });

  test("no records, no text", () => {
    expect(provenanceText([])).toBeNull();
  });
});

describe("in the flow", () => {
  test("the Tickets step shows the versions after generating, and records them on the draft", async () => {
    const fake = new FakeApi().install();
    fake.saveSettingElsewhere("prompt_tickets", (fake.active("prompt_tickets").content as string) + "\nBe concise.");
    const epicsOnly = { ...structuredClone(SAMPLE), epics: SAMPLE.epics.map((e) => ({ ...structuredClone(e), tickets: [] })) };
    const draft = fake.addDraft({ step: "epics", backlog: epicsOnly, proposals: [record("epics", [], 1, 1, "fake")] });
    renderApp(`/drafts/${draft.id}`, fake);
    await userEvent.click(await screen.findByRole("button", { name: "Generate tickets (3 epics)" }));
    const line = await screen.findByLabelText("Generated with");
    expect(line.textContent).toBe("Generated with rules v1 · epics prompt v1 · tickets prompt v2 · model fake");
    expect(fake.drafts.get(draft.id)!.proposals[0]).toMatchObject({ pass: "tickets", epic_ids: ["E1", "E2", "E3"], prompt_version: 2 });
  });

  test("Results offers Resume with current mapping once the mapping changed, and it sends the opt-in", async () => {
    const fake = new FakeApi().install();
    fake.failAtOrdinal = 5;
    const draft = fake.addDraft({ step: "plan", backlog: structuredClone(SAMPLE) });
    vi.spyOn(window, "confirm").mockReturnValue(true);
    const first = renderApp(`/drafts/${draft.id}`, fake);
    await userEvent.click(await screen.findByRole("button", { name: "Create 11 issues in EXP" }));
    await screen.findByText(/Stopped before the end/);
    expect(screen.getByRole("button", { name: "Resume" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Resume with current mapping/ })).toBeNull();
    expect(screen.getByLabelText("Jira mapping versions").textContent).toBe("Jira mapping: v1");

    // An architect fixes the mapping in Settings (v2); the TL reopens the Results step.
    fake.saveSettingElsewhere("jira_mapping", { ...(fake.active("jira_mapping").content as object), story_points_field: "customfield_10016" } as never);
    first.unmount();
    renderApp(`/drafts/${draft.id}`, fake);
    await userEvent.click(await screen.findByRole("button", { name: "Resume with current mapping (v2)" }));

    expect(await screen.findByText("Completed: every item was created.")).toBeTruthy();
    const runId = [...fake.runs.keys()][0]!;
    expect(fake.callsTo(`POST /api/jira/runs/${runId}/resume`)).toHaveLength(1);
    expect(fake.callsTo(`POST /api/jira/runs/${runId}/resume`)[0]!.body).toEqual({ background: true, use_current_mapping: true });
    expect(screen.getByLabelText("Jira mapping versions").textContent).toBe("Jira mapping: v1 → v2");
  });
});
