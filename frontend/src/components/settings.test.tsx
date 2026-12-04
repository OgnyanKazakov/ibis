import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, test, vi } from "vitest";
import type { JiraMapping } from "../api/types";
import { FakeApi, SEED_SETTINGS } from "../test/fakeApi";
import { renderApp } from "../test/render";

beforeEach(() => {
  try {
    window.localStorage.clear();
  } catch {
    /* ignore */
  }
});

const editor = (label: string) => screen.getByRole("textbox", { name: label }) as HTMLTextAreaElement;
const saveButton = () => screen.getByRole("button", { name: /^Save as version \d+$/ }) as HTMLButtonElement;

async function openSettings(path = "/settings", fake = new FakeApi().install()) {
  renderApp(path, fake);
  await screen.findByRole("heading", { name: "Settings" });
  return fake;
}

describe("Settings page", () => {
  test("opens from the header on the Breakdown rules tab with the active version", async () => {
    renderApp("/", new FakeApi().install());
    await userEvent.click(within(screen.getByRole("navigation", { name: "Main" })).getByRole("link", { name: "Settings" }));
    await screen.findByRole("heading", { name: "Settings" });
    await waitFor(() => expect(window.location.pathname).toBe("/settings/rules"));
    const tab = screen.getByRole("link", { name: "Breakdown rules" });
    expect(tab.getAttribute("aria-current")).toBe("page");
    expect((await screen.findByLabelText("Active version")).textContent).toContain("version 1 by seed");
    expect(editor("Breakdown rules").value).toBe(SEED_SETTINGS.rules);
  });

  test("save needs a change and an author; the author is remembered", async () => {
    const fake = await openSettings("/settings/rules");
    await screen.findByLabelText("Active version");
    expect(saveButton().disabled).toBe(true);
    await userEvent.type(editor("Breakdown rules"), "{End}{Enter}Stories are at most 5 points.");
    expect(saveButton().disabled).toBe(true); // no author yet
    await userEvent.type(screen.getByRole("textbox", { name: "Your name" }), "Dana");
    await userEvent.type(screen.getByRole("textbox", { name: "Note (optional)" }), "smaller stories");
    await userEvent.click(saveButton());

    expect(await screen.findByText("Saved as version 2. It applies to the next proposal or run.")).toBeTruthy();
    expect(fake.active("rules")).toMatchObject({ version: 2, author: "Dana", note: "smaller stories" });
    expect(fake.active("rules").content).toContain("Stories are at most 5 points.");

    await userEvent.click(screen.getByRole("link", { name: "Epics prompt" }));
    await screen.findByLabelText("Active version");
    expect((screen.getByRole("textbox", { name: "Your name" }) as HTMLInputElement).value).toBe("Dana");
  });

  test("works when browser storage is unavailable", async () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    const fake = await openSettings("/settings/rules");
    await screen.findByLabelText("Active version");
    await userEvent.type(editor("Breakdown rules"), "{End} More.");
    await userEvent.type(screen.getByRole("textbox", { name: "Your name" }), "Dana");
    await userEvent.click(saveButton());
    await screen.findByText(/Saved as version 2/);
    expect(fake.active("rules").author).toBe("Dana");
  });

  test("an invalid prompt shows the problem and keeps the text", async () => {
    await openSettings("/settings/prompt_tickets");
    const help = await screen.findByRole("region", { name: "Placeholders" });
    expect(within(help).getAllByRole("listitem").map((li) => li.textContent?.split(":")[0])).toEqual([
      "{{rules}} (required)",
      "{{schema}} (required)",
      "{{extra_instructions}} ",
      "{{epic}} (required)",
      "{{other_epics}} ",
    ]);
    const text = editor("Tickets prompt");
    const broken = text.value.replace("Epic: {{epic}}", "Epic: (see above)");
    await userEvent.clear(text);
    await userEvent.click(text);
    await userEvent.paste(broken);
    await userEvent.type(screen.getByRole("textbox", { name: "Your name" }), "Dana");
    await userEvent.click(saveButton());
    const alert = await screen.findByText("This version was not saved: fix these problems first.");
    expect(alert.parentElement!.textContent).toContain("required placeholder {{epic}} is missing");
    expect(editor("Tickets prompt").value).toBe(broken);
  });

  test("a conflict offers to load the newer version", async () => {
    const fake = await openSettings("/settings/rules");
    await screen.findByLabelText("Active version");
    fake.saveSettingElsewhere("rules", "Rules from Ben", "Ben");
    await userEvent.type(editor("Breakdown rules"), "{End} Mine.");
    await userEvent.type(screen.getByRole("textbox", { name: "Your name" }), "Dana");
    await userEvent.click(saveButton());
    expect(await screen.findByText(/Someone saved a newer version \(v2 by Ben\)/)).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Load the newer version (discard my edits)" }));
    expect(editor("Breakdown rules").value).toBe("Rules from Ben");
    expect(screen.getByLabelText("Active version").textContent).toContain("version 2 by Ben");
  });

  test("the Jira mapping form saves typed fields", async () => {
    const fake = await openSettings("/settings/jira_mapping");
    await screen.findByLabelText("Active version");
    const spike = screen.getByRole("textbox", { name: "Spike" });
    await userEvent.clear(spike);
    await userEvent.type(spike, "Task");
    await userEvent.type(screen.getByRole("textbox", { name: "Story points field" }), "customfield_10016");
    await userEvent.type(screen.getByRole("textbox", { name: /Default labels/ }), "spec2backlog, mobile");
    await userEvent.type(screen.getByRole("textbox", { name: "Your name" }), "Dana");
    await userEvent.click(saveButton());
    await screen.findByText(/Saved as version 2/);
    const saved = fake.active("jira_mapping").content as JiraMapping;
    expect(saved.issue_types.Spike).toBe("Task");
    expect(saved.story_points_field).toBe("customfield_10016");
    expect(saved.default_labels).toEqual(["spec2backlog", "mobile"]);
  });

  test("a malformed field ID is refused with the field named", async () => {
    await openSettings("/settings/jira_mapping");
    await screen.findByLabelText("Active version");
    await userEvent.type(screen.getByRole("textbox", { name: "Story points field" }), "points");
    await userEvent.type(screen.getByRole("textbox", { name: "Your name" }), "Dana");
    await userEvent.click(saveButton());
    expect(await screen.findByText(/story_points_field: must be empty or look like "customfield_10016"/)).toBeTruthy();
  });

  test("an unknown document shows a message", async () => {
    await openSettings("/settings/model");
    expect(screen.getByText("There is no such settings page.")).toBeTruthy();
  });
});

describe("History, diff and restore", () => {
  async function withVersions() {
    const fake = new FakeApi().install();
    fake.saveSettingElsewhere("rules", `${SEED_SETTINGS.rules}\nSpikes are time-boxed to 2 days.`, "Ana");
    fake.saveSettingElsewhere("rules", "Completely new rules.", "Ben");
    await openSettings("/settings/rules", fake);
    await screen.findByLabelText("Active version");
    return fake;
  }

  test("history lists versions newest first", async () => {
    await withVersions();
    const rows = within(screen.getByRole("table", { name: "Versions" })).getAllByRole("row").slice(1);
    expect(rows.map((r) => within(r).getAllByRole("cell").slice(0, 2).map((c) => c.textContent))).toEqual([
      ["v3 (active)", "Ben"],
      ["v2", "Ana"],
      ["v1", "seed"],
    ]);
  });

  test("diff with previous marks added and removed lines", async () => {
    await withVersions();
    await userEvent.click(screen.getByRole("button", { name: "Diff version 2 with previous" }));
    const panel = screen.getByRole("region", { name: "Diff v1 to v2" });
    expect(within(panel).getAllByLabelText("added").map((l) => l.textContent)).toEqual(["+Spikes are time-boxed to 2 days."]);
    expect(within(panel).queryAllByLabelText("removed")).toHaveLength(0);

    await userEvent.click(screen.getByRole("button", { name: "Diff version 2 with active" }));
    const toActive = screen.getByRole("region", { name: "Diff v2 to v3" });
    expect(within(toActive).getAllByLabelText("removed")).toHaveLength(4);
    expect(within(toActive).getAllByLabelText("added").map((l) => l.textContent)).toEqual(["+Completely new rules."]);
  });

  test("view shows a version's content", async () => {
    await withVersions();
    await userEvent.click(screen.getByRole("button", { name: "View version 1" }));
    expect(within(screen.getByRole("region", { name: "Version 1" })).getByText(/Stories are at most 8 points/)).toBeTruthy();
  });

  test("restore asks first, then adds 'Restored version N' at the top and loads it", async () => {
    const fake = await withVersions();
    await userEvent.type(screen.getByRole("textbox", { name: "Your name" }), "Lee");
    const confirm = vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValueOnce(true);
    await userEvent.click(screen.getByRole("button", { name: "Restore version 2" }));
    expect(confirm.mock.calls[0]![0]).toBe(
      "Make version 2 of the Breakdown rules active again? It becomes version 4; nothing is deleted.",
    );
    expect(fake.settings.get("rules")).toHaveLength(3); // cancelled: nothing happened

    await userEvent.click(screen.getByRole("button", { name: "Restore version 2" }));
    expect(await screen.findByText("Restored version 2 as version 4.")).toBeTruthy();
    expect(fake.active("rules")).toMatchObject({ version: 4, author: "Lee", note: "Restored version 2" });
    expect(editor("Breakdown rules").value).toContain("Spikes are time-boxed to 2 days.");
    await waitFor(() => {
      const top = within(screen.getByRole("table", { name: "Versions" })).getAllByRole("row")[1]!;
      expect(top.textContent).toContain("Restored version 2");
    });
  });

  test("restore without a name asks for it", async () => {
    const fake = await withVersions();
    await userEvent.click(screen.getByRole("button", { name: "Restore version 1" }));
    expect(screen.getByText("Fill in Your name above before restoring.")).toBeTruthy();
    expect(fake.settings.get("rules")).toHaveLength(3);
  });
});
