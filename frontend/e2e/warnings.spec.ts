// Review warnings in a real browser: they follow edits and the Settings limits.

import { expect, test } from "@playwright/test";
import { acceptDialogs, activeVersion, field, newDraft, proposeToTickets, restoreSettings, saveSettings } from "./helpers";

test("a duplicate and a cycle appear and go away; the epic limit comes from Settings", async ({ page }) => {
  acceptDialogs(page);
  await newDraft(page);
  await proposeToTickets(page);
  const draftUrl = page.url();
  const warnings = page.getByRole("region", { name: /^Review warnings/ });
  await expect(warnings).toHaveAccessibleName("Review warnings (0)");

  // Duplicate summaries
  const original = await field(page, "E2-T1", "summary").inputValue();
  await field(page, "E2-T1", "summary").fill("Queue expense submissions while offline");
  await expect(warnings).toContainText("Duplicate tickets: E1-T2 and E2-T1 have the same summary");
  await expect(page.getByRole("button", { name: "Continue to dry-run" })).toBeEnabled(); // warnings never block
  await field(page, "E2-T1", "summary").fill(original);
  await expect(warnings).toHaveAccessibleName("Review warnings (0)");

  // A cycle: E1-T2 already depends on E1-T1; make E1-T1 depend on E1-T2
  const ticket = page.getByRole("group", { name: "Ticket E1-T1" });
  await ticket.getByText("Depends on (0)").click();
  const checkbox = ticket.getByRole("checkbox", { name: /^E1-T2:/ });
  await checkbox.check();
  await expect(warnings).toContainText("Dependency cycle: E1-T1 → E1-T2 → E1-T1");
  await checkbox.uncheck();
  await expect(warnings).toHaveAccessibleName("Review warnings (0)");

  // Lower the epic limit in Settings; the draft warns about every epic with more tickets
  await page.goto("/settings/review_checks");
  const before = await activeVersion(page);
  await page.getByRole("spinbutton", { name: "Maximum tickets per epic" }).fill("1");
  await saveSettings(page);
  await page.goto(draftUrl);
  await expect(page.getByRole("region", { name: /^Review warnings/ })).toContainText(
    "Epic E1 has 2 tickets, more than the limit of 1",
  );

  await page.goto("/settings/review_checks");
  await restoreSettings(page, before);
  await expect(page.getByRole("spinbutton", { name: "Maximum tickets per epic" })).toHaveValue("12");
});
