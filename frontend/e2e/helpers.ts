// Shared helpers for the browser e2e specs. The backend under test is started by
// backend/tests/e2e/serve_e2e.py (see playwright.config.ts); its fake Jira is
// controlled through the URL served at /_e2e/jira.

import { expect, type APIRequestContext, type Page } from "@playwright/test";

export const PRD = `# Expense receipts (e2e)

Employees attach receipt photos to expenses from the mobile app. Fields are
pre-filled from the receipt. Receipts are stored for 7 years and shown to approvers.

E2E-PRD-MARKER`;

export interface JiraIssueFields {
  summary: string;
  issuetype: { name: string };
  labels: string[];
  parent?: { key: string };
  [field: string]: unknown;
}

export interface JiraState {
  issues: Record<string, JiraIssueFields>;
  links: { type: { name: string }; inwardIssue: { key: string }; outwardIssue: { key: string } }[];
  writes: unknown[];
}

export class FakeJira {
  private constructor(
    private readonly request: APIRequestContext,
    readonly url: string,
  ) {}

  static async connect(request: APIRequestContext): Promise<FakeJira> {
    const response = await request.get("/_e2e/jira");
    expect(response.ok()).toBe(true);
    return new FakeJira(request, ((await response.json()) as { url: string }).url);
  }

  async reset(): Promise<void> {
    expect((await this.request.post(`${this.url}/_control/reset`)).ok()).toBe(true);
  }

  /** {5: 400}: the 5th write from now answers 400, once. */
  async failWrites(plan: Record<number, number>): Promise<void> {
    expect((await this.request.post(`${this.url}/_control/fail`, { data: plan })).ok()).toBe(true);
  }

  async state(): Promise<JiraState> {
    return (await (await this.request.get(`${this.url}/_control/state`)).json()) as JiraState;
  }
}

/** Accept every confirmation dialog (create, regenerate, restore…), recording their messages. */
export function acceptDialogs(page: Page): string[] {
  const messages: string[] = [];
  page.on("dialog", (dialog) => {
    messages.push(dialog.message());
    void dialog.accept();
  });
  return messages;
}

/** New draft on the Spec step with the PRD pasted and project LM chosen. */
export async function newDraft(page: Page, prd = PRD): Promise<void> {
  await page.goto("/");
  await page.getByRole("button", { name: "New draft" }).click();
  await expect(page.getByRole("heading", { name: "1. Paste the PRD" })).toBeVisible();
  await page.getByRole("textbox", { name: "PRD (markdown or plain text)" }).fill(prd);
  await page.getByRole("combobox", { name: "Jira project" }).selectOption("LM");
}

/** From a filled Spec step to the Tickets step, keeping all proposed epics. */
export async function proposeToTickets(page: Page): Promise<void> {
  await page.getByRole("button", { name: "Propose epics" }).click();
  await expect(page.getByRole("heading", { name: "2. Review the epics" })).toBeVisible();
  await page.getByRole("button", { name: /^Generate tickets \(\d+ epics?\)$/ }).click();
  await expect(page.getByRole("heading", { name: "3. Review the tickets" })).toBeVisible();
}

/** Wait until the latest edit is autosaved. */
export async function saved(page: Page): Promise<void> {
  await expect(page.getByRole("status").filter({ hasText: /^Saved$/ })).toBeVisible();
}

export const field = (page: Page, itemId: string, name: string) => page.locator(`#field-${itemId}-${name}`);

/** The active version number shown on the open Settings tab. */
export async function activeVersion(page: Page): Promise<number> {
  const text = (await page.getByLabel("Active version").textContent()) ?? "";
  const match = /version (\d+)/.exec(text);
  expect(match, `active version in "${text}"`).not.toBeNull();
  return Number(match![1]);
}

/** Save the open Settings tab as the given author; returns the new version. */
export async function saveSettings(page: Page, author = "E2E architect"): Promise<number> {
  const before = await activeVersion(page);
  await page.getByRole("textbox", { name: "Your name" }).fill(author);
  await page.getByRole("button", { name: `Save as version ${before + 1}` }).click();
  await expect(page.getByText(`Saved as version ${before + 1}. It applies to the next proposal or run.`)).toBeVisible();
  return before + 1;
}

/** Restore a version on the open Settings tab (dialogs must be accepted by acceptDialogs). */
export async function restoreSettings(page: Page, version: number, author = "E2E architect"): Promise<void> {
  const before = await activeVersion(page);
  await page.getByRole("textbox", { name: "Your name" }).fill(author);
  await page.getByRole("button", { name: `Restore version ${version}` }).click();
  await expect(page.getByText(`Restored version ${version} as version ${before + 1}.`)).toBeVisible();
}
