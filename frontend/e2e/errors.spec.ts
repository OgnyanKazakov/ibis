// Error states in a real browser.

import { expect, test } from "@playwright/test";

test("an unknown draft shows a not-found message, also after a reload", async ({ page }) => {
  await page.goto("/drafts/does-not-exist");
  await expect(page.getByText("This draft does not exist (it may have been deleted).")).toBeVisible();
  await page.reload();
  await expect(page.getByText("This draft does not exist (it may have been deleted).")).toBeVisible();
  await page.getByRole("link", { name: "Back to drafts" }).click();
  await expect(page.getByRole("heading", { name: "Drafts" })).toBeVisible();
});

test("the backend-unreachable banner appears and Retry clears it", async ({ page }) => {
  await page.route("**/api/health", (route) => route.abort("connectionrefused"));
  await page.goto("/");
  const banner = page.getByRole("alert", { name: "Backend unreachable" });
  await expect(banner).toContainText("Cannot reach the backend.");
  await page.unroute("**/api/health");
  await banner.getByRole("button", { name: "Retry" }).click();
  await expect(banner).toHaveCount(0);
  await expect(page.getByText(/Jira: cloud/)).toBeVisible();
});

test("an unexpected server error shows a reference", async ({ page }) => {
  await page.route("**/api/drafts", (route) =>
    route.fulfill({
      status: 500,
      contentType: "application/json",
      body: JSON.stringify({ error: "internal_error", message: "Unexpected server error", request_id: "e2e-ref-1" }),
    }),
  );
  await page.goto("/");
  await expect(page.getByText("The server hit an unexpected error.")).toBeVisible();
  await expect(page.getByText("Reference: e2e-ref-1")).toBeVisible();
});
