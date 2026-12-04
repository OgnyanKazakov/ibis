import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, test, vi } from "vitest";
import { FakeApi, SAMPLE } from "../test/fakeApi";
import { renderApp } from "../test/render";

function seeded() {
  const fake = new FakeApi().install();
  const older = fake.addDraft({ title: "Older draft", step: "spec", updated_at: "2026-11-01T10:00:00Z" });
  const newer = fake.addDraft({
    title: "Expense receipts",
    step: "tickets",
    backlog: structuredClone(SAMPLE),
    updated_at: "2026-11-30T10:00:00Z",
  });
  return { fake, older, newer };
}

describe("draft list", () => {
  test("lists drafts newest first with their step", async () => {
    const { fake } = seeded();
    renderApp("/", fake);
    const rows = await screen.findAllByRole("row");
    const cells = rows.slice(1).map((r) => within(r).getAllByRole("cell").map((c) => c.textContent));
    expect(cells.map((c) => [c[0], c[2]])).toEqual([
      ["Expense receipts", "Tickets"],
      ["Older draft", "Spec"],
    ]);
  });

  test("opening a draft shows its saved step and content", async () => {
    const { fake, newer } = seeded();
    renderApp("/", fake);
    await userEvent.click(await screen.findByRole("link", { name: "Expense receipts" }));
    expect(await screen.findByRole("heading", { name: "3. Review the tickets" })).toBeTruthy();
    expect(window.location.pathname).toBe(`/drafts/${newer.id}`);
    expect(screen.getByRole("button", { name: "3. Tickets" }).getAttribute("aria-current")).toBe("step");
    expect((document.getElementById("field-E1-T1-summary") as HTMLInputElement).value).toBe("Capture a receipt photo with the camera");
  });

  test("delete asks for confirmation", async () => {
    const { fake, older } = seeded();
    const confirm = vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValueOnce(true);
    renderApp("/", fake);
    const button = await screen.findByRole("button", { name: "Delete Older draft" });
    await userEvent.click(button);
    expect(fake.drafts.has(older.id)).toBe(true);
    await userEvent.click(button);
    await waitFor(() => expect(screen.queryByText("Older draft")).toBeNull());
    expect(fake.drafts.has(older.id)).toBe(false);
    expect(confirm.mock.calls[0]![0]).toContain('Delete the draft "Older draft"?');
  });

  test("new draft opens on the Spec step", async () => {
    const fake = new FakeApi().install();
    renderApp("/", fake);
    await userEvent.click(await screen.findByRole("button", { name: "New draft" }));
    expect(await screen.findByRole("heading", { name: "1. Paste the PRD" })).toBeTruthy();
    expect(fake.drafts.size).toBe(1);
  });
});

describe("routing and errors", () => {
  test("an unknown draft shows a not-found message", async () => {
    renderApp("/drafts/does-not-exist");
    expect(await screen.findByText("This draft does not exist (it may have been deleted).")).toBeTruthy();
  });

  test("an unknown page shows a not-found message", async () => {
    renderApp("/nope/nope");
    expect(await screen.findByText("Page not found.")).toBeTruthy();
  });

  test("backend down: the list shows a plain-language error", async () => {
    window.history.replaceState(null, "", "/");
    const { render } = await import("@testing-library/react");
    const { App } = await import("../App");
    render(<App />); // fetch stays blocked
    expect(await screen.findByRole("alert", { name: "Backend unreachable" })).toBeTruthy();
    expect((await screen.findAllByText("Cannot reach the backend.")).length).toBe(2); // banner + the list's own error
  });

  test("steps not yet reachable are disabled", async () => {
    const fake = new FakeApi().install();
    const draft = fake.addDraft({ step: "spec" });
    renderApp(`/drafts/${draft.id}`, fake);
    await screen.findByRole("heading", { name: "1. Paste the PRD" });
    for (const name of ["2. Epics", "3. Tickets", "4. Dry-run", "5. Results"]) {
      expect((screen.getByRole("button", { name }) as HTMLButtonElement).disabled).toBe(true);
    }
  });
});
