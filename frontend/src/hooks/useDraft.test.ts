import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import type { Draft } from "../api/types";
import { FakeApi } from "../test/fakeApi";
import { timing } from "../timing";
import { useDraft } from "./useDraft";

const flush = (ms = 0) => act(async () => void (await vi.advanceTimersByTimeAsync(ms)));

let fake: FakeApi;
let draft: Draft;

beforeEach(() => {
  vi.useFakeTimers();
  timing.autosaveMs = 1000;
  fake = new FakeApi().install();
  draft = fake.addDraft({ spec_text: "v0" });
});

afterEach(() => {
  vi.useRealTimers();
});

async function loaded() {
  const hook = renderHook(() => useDraft(draft.id));
  await flush();
  expect(hook.result.current.status).toBe("ready");
  return hook;
}

const puts = () => fake.callsTo(`PUT /api/drafts/${draft.id}`);
const setSpec = (text: string) => (d: Draft) => ({ ...d, spec_text: text });

describe("autosave", () => {
  test("rapid edits produce a single save after the debounce, then 'saved'", async () => {
    const { result } = await loaded();
    for (let i = 1; i <= 5; i++) {
      act(() => result.current.edit(setSpec(`v${i}`)));
      await flush(100);
    }
    expect(result.current.saveState).toBe("unsaved");
    await flush(899);
    expect(puts()).toHaveLength(0);
    await flush(1);
    await flush();
    expect(puts()).toHaveLength(1);
    expect(puts()[0]!.body).toMatchObject({ base_revision: 1, spec_text: "v5" });
    expect(result.current.saveState).toBe("saved");
    expect(fake.drafts.get(draft.id)!.revision).toBe(2);
  });

  test("a step change saves immediately", async () => {
    const { result } = await loaded();
    act(() => result.current.goTo("epics"));
    await flush();
    expect(puts()).toHaveLength(1);
    expect(puts()[0]!.body).toMatchObject({ step: "epics" });
  });

  test("edits made during a save trigger one more save with the new revision", async () => {
    const { result } = await loaded();
    act(() => result.current.goTo("epics")); // save 1 in flight
    act(() => result.current.edit(setSpec("during")));
    await flush();
    await flush(1000);
    expect(puts().map((c) => (c.body as { base_revision: number }).base_revision)).toEqual([1, 2]);
    expect(fake.drafts.get(draft.id)!.spec_text).toBe("during");
    expect(result.current.saveState).toBe("saved");
  });

  test("beforeunload warns only while edits are unsaved", async () => {
    const { result } = await loaded();
    const fire = () => {
      const event = new Event("beforeunload", { cancelable: true });
      window.dispatchEvent(event);
      return event.defaultPrevented;
    };
    expect(fire()).toBe(false);
    act(() => result.current.edit(setSpec("x")));
    expect(fire()).toBe(true);
    await flush(1000);
    expect(fire()).toBe(false);
  });
});

describe("conflicts", () => {
  async function conflicted() {
    const hook = await loaded();
    fake.editElsewhere(draft.id, { spec_text: "from the other tab" }); // server now at revision 2
    act(() => hook.result.current.edit(setSpec("mine")));
    await flush(1000);
    await flush();
    return hook;
  }

  test("a 409 stops autosaving and exposes the newer version", async () => {
    const { result } = await conflicted();
    expect(result.current.saveState).toBe("conflict");
    expect(result.current.conflict?.spec_text).toBe("from the other tab");
    act(() => result.current.edit(setSpec("more")));
    await flush(5000);
    expect(puts()).toHaveLength(1); // only the rejected one
  });

  test("load newer replaces local edits and resumes saving", async () => {
    const { result } = await conflicted();
    act(() => result.current.loadNewer());
    expect(result.current.draft?.spec_text).toBe("from the other tab");
    expect(result.current.saveState).toBe("saved");
    act(() => result.current.edit(setSpec("after load")));
    await flush(1000);
    await flush();
    expect(puts().at(-1)!.body).toMatchObject({ base_revision: 2, spec_text: "after load" });
    expect(fake.drafts.get(draft.id)!.spec_text).toBe("after load");
  });

  test("overwrite sends the local version based on the server's revision", async () => {
    const { result } = await conflicted();
    act(() => result.current.overwrite());
    await flush();
    expect(puts().at(-1)!.body).toMatchObject({ base_revision: 2, spec_text: "mine" });
    expect(fake.drafts.get(draft.id)!).toMatchObject({ spec_text: "mine", revision: 3 });
    expect(result.current.saveState).toBe("saved");
  });
});
