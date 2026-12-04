// The whole TL flow in a real browser against the real backend:
// PRD -> epics (one deleted) -> tickets (edited, moved) -> reload -> dry-run ->
// create (Jira fails once) -> resume -> links; then the fake Jira is checked.

import { expect, test } from "@playwright/test";
import { acceptDialogs, FakeJira, field, newDraft, saved } from "./helpers";

test("PRD to Jira: edits survive a reload, a failed write is resumed without duplicates", async ({ page, request }) => {
  const jira = await FakeJira.connect(request);
  await jira.reset();
  const dialogs = acceptDialogs(page);

  // 1. Spec
  await newDraft(page);
  await page.getByRole("button", { name: "Propose epics" }).click();

  // 2. Epics: open questions shown, delete E3, generate tickets for the other two
  await expect(page.getByRole("heading", { name: "2. Review the epics" })).toBeVisible();
  await expect(page.getByRole("heading", { name: /^Open questions \(\d+\)$/ })).toBeVisible();
  await expect(page.getByRole("group", { name: /^Epic E\d$/ })).toHaveCount(3);
  await page.getByRole("button", { name: "Delete E3" }).click();
  await expect(page.getByRole("group", { name: /^Epic E\d$/ })).toHaveCount(2);
  await page.getByRole("button", { name: "Generate tickets (2 epics)" }).click();

  // 3. Tickets: provenance, edit a summary, move a ticket to the other epic
  await expect(page.getByRole("heading", { name: "3. Review the tickets" })).toBeVisible();
  await expect(page.getByLabel("Generated with")).toHaveText(
    "Generated with rules v1 · epics prompt v1 · tickets prompt v1 · model fake",
  );
  await field(page, "E1-T1", "summary").fill("Capture a receipt photo (edited in e2e)");
  await page.getByRole("combobox", { name: "Move E2-T1 to epic" }).selectOption("E1");
  await expect(page.getByRole("region", { name: "Epic E1" }).getByRole("group", { name: "Ticket E2-T1" })).toBeVisible();
  await saved(page);

  // Reload: the same draft, step and edits come back from the server
  const draftUrl = page.url();
  await page.reload();
  expect(page.url()).toBe(draftUrl);
  await expect(page.getByRole("heading", { name: "3. Review the tickets" })).toBeVisible();
  await expect(field(page, "E1-T1", "summary")).toHaveValue("Capture a receipt photo (edited in e2e)");
  await expect(page.getByRole("region", { name: "Epic E1" }).getByRole("group", { name: "Ticket E2-T1" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Epic E3" })).toHaveCount(0);

  // 4. Dry-run: 2 epics, 4 tickets, 2 sub-tasks = 8 issues, plus 2 links
  await page.getByRole("button", { name: "Continue to dry-run" }).click();
  await expect(page.getByRole("heading", { name: "4. Dry-run" })).toBeVisible();
  await expect(page.getByRole("list", { name: "Planned requests" }).getByRole("listitem")).toHaveCount(10);

  // 5. Create; Jira rejects the 5th write once
  await jira.failWrites({ 5: 400 });
  await page.getByRole("button", { name: "Create 8 issues in LM" }).click();
  expect(dialogs.at(-1)).toMatch(/^Create 8 issues and 2 links in Jira project LM\?/);
  await expect(page.getByRole("heading", { name: "5. Results" })).toBeVisible();
  await expect(page.getByText(/^Stopped before the end/)).toBeVisible();
  await expect(page.getByText("Simulated failure (e2e)").first()).toBeVisible();

  // 6. Resume to completed, every issue linked
  await page.getByRole("button", { name: "Resume", exact: true }).click();
  await expect(page.getByText("Completed: every item was created.")).toBeVisible();
  await expect(page.getByText("Created 10 of 10 items")).toBeVisible();
  const links = page.getByRole("table", { name: "Run items" }).getByRole("link");
  await expect(links).toHaveCount(8);
  for (const href of await links.evaluateAll((as) => as.map((a) => (a as HTMLAnchorElement).href))) {
    expect(href).toMatch(/\/browse\/LM-\d+$/);
  }
  // The draft is locked now: earlier steps are disabled
  await expect(page.getByRole("button", { name: "3. Tickets" })).toBeDisabled();

  // 7. The fake Jira: each item exactly once, correct parents, links blocker -> dependent
  const state = await jira.state();
  const issues = Object.entries(state.issues);
  expect(issues).toHaveLength(8);
  const summaries = issues.map(([, f]) => f.summary);
  expect(new Set(summaries).size).toBe(8);
  const keyOf = (summary: string) => issues.find(([, f]) => f.summary === summary)![0];
  const epicCapture = keyOf("Capture receipts in the mobile app");
  const moved = state.issues[keyOf("Evaluate OCR providers for receipt extraction")]!;
  expect(moved.parent).toEqual({ key: epicCapture }); // the moved ticket sits under its new epic
  const edited = state.issues[keyOf("Capture a receipt photo (edited in e2e)")]!;
  expect(edited.parent).toEqual({ key: epicCapture });
  const subtasks = issues.filter(([, f]) => f.issuetype.name === "Sub-task");
  expect(subtasks).toHaveLength(2);
  for (const [, f] of subtasks) expect(f.parent).toEqual({ key: keyOf("Capture a receipt photo (edited in e2e)") });
  expect(state.links).toHaveLength(2);
  expect(issues.every(([, f]) => f.labels.some((l) => /^s2b-[0-9a-f]{8}$/.test(l)))).toBe(true);
});
