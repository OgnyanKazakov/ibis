// Settings in a real browser: a saved version reaches the next proposal, diffs
// mark changed lines, restore works, and the Jira mapping drives the dry-run.
// Everything changed here is restored at the end, so other specs are unaffected.

import { expect, test } from "@playwright/test";
import { acceptDialogs, activeVersion, newDraft, proposeToTickets, restoreSettings, saveSettings } from "./helpers";

test("a new rules version is used and named, can be diffed and restored", async ({ page }) => {
  const dialogs = acceptDialogs(page);
  await page.goto("/");
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Settings" }).click();
  await expect(page).toHaveURL(/\/settings\/rules$/);
  const original = await activeVersion(page);

  const rules = page.getByRole("textbox", { name: "Breakdown rules" });
  await rules.fill(`${(await rules.inputValue()).trimEnd()}\nStories are at most 5 points (e2e).\n`);
  await page.getByRole("textbox", { name: "Note (optional)" }).fill("smaller stories");
  const saved = await saveSettings(page);

  // The next proposal uses it, and the Tickets step names it.
  await newDraft(page);
  await proposeToTickets(page);
  await expect(page.getByLabel("Generated with")).toContainText(`rules v${saved}`);

  // Diff with the previous version marks the added line.
  await page.goto("/settings/rules");
  await page.getByRole("button", { name: `Diff version ${saved} with previous` }).click();
  const diff = page.getByRole("region", { name: `Diff v${original} to v${saved}` });
  await expect(diff.getByLabel("added")).toHaveText(["+Stories are at most 5 points (e2e)."]);
  await expect(diff.getByLabel("removed")).toHaveCount(0);

  // Restore the original: a new version with the old content.
  await restoreSettings(page, original);
  expect(dialogs.at(-1)).toContain(`Make version ${original} of the Breakdown rules active again?`);
  await expect(page.getByRole("textbox", { name: "Breakdown rules" })).not.toHaveValue(/at most 5 points \(e2e\)/);
  await expect(page.getByRole("table", { name: "Versions" }).getByRole("row").nth(1)).toContainText(`Restored version ${original}`);
});

test("the Jira mapping in Settings drives the dry-run", async ({ page }) => {
  acceptDialogs(page);
  await page.goto("/settings/jira_mapping");
  const original = await activeVersion(page);
  await page.getByRole("textbox", { name: "Spike", exact: true }).fill("Task");
  await saveSettings(page);

  await newDraft(page);
  await proposeToTickets(page);
  await page.getByRole("button", { name: "Continue to dry-run" }).click();
  const summary = page.getByLabel("Plan summary");
  await expect(summary).toContainText("Jira issue types needed");
  await expect(summary).not.toContainText("Spike");
  // E2-T1 is a Spike in the proposal; its planned request now uses the mapped type.
  const spikeStep = page.getByRole("list", { name: "Planned requests" }).getByRole("listitem").filter({ hasText: "E2-T1: Evaluate OCR providers" });
  await spikeStep.locator("summary").click();
  await expect(spikeStep.locator("pre")).toContainText('"issuetype": {\n      "name": "Task"');

  await page.goto("/settings/jira_mapping");
  await restoreSettings(page, original);
  await expect(page.getByRole("textbox", { name: "Spike", exact: true })).toHaveValue("Spike");
});
