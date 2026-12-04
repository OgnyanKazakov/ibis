import { act, renderHook, waitFor } from "@testing-library/react";
import { expect, test } from "vitest";
import { FakeApi, SEED_SETTINGS } from "../test/fakeApi";
import { useSettingsDocument } from "./useSettingsDocument";

async function loaded(document: Parameters<typeof useSettingsDocument>[0], fake = new FakeApi().install()) {
  const hook = renderHook(() => useSettingsDocument(document));
  await waitFor(() => expect(hook.result.current.status).toBe("ready"));
  return { fake, ...hook };
}

test("loads the active version and its history", async () => {
  const { result } = await loaded("rules");
  expect(result.current.active?.version).toBe(1);
  expect(result.current.content).toBe(SEED_SETTINGS.rules);
  await waitFor(() => expect(result.current.history.map((v) => v.version)).toEqual([1]));
  expect(result.current.dirty).toBe(false);
});

test("a save sends the base version and the author, then becomes active", async () => {
  const { result, fake } = await loaded("rules");
  act(() => result.current.setContent("Stories are at most 5 points."));
  expect(result.current.dirty).toBe(true);
  let ok = false;
  await act(async () => {
    ok = await result.current.save("  Dana ", " smaller stories ");
  });
  expect(ok).toBe(true);
  expect(fake.callsTo("PUT /api/settings/rules")[0]!.body).toEqual({
    base_version: 1,
    author: "Dana",
    note: "smaller stories",
    content: "Stories are at most 5 points.",
  });
  expect(result.current.active?.version).toBe(2);
  expect(result.current.dirty).toBe(false);
  await waitFor(() => expect(result.current.history.map((v) => v.version)).toEqual([2, 1]));
});

test("a 409 exposes the newer version and load newer adopts it", async () => {
  const { result, fake } = await loaded("rules");
  fake.saveSettingElsewhere("rules", "Their rules");
  act(() => result.current.setContent("My rules"));
  await act(async () => void (await result.current.save("Dana", "")));
  expect(result.current.conflict?.content).toBe("Their rules");
  expect(result.current.content).toBe("My rules"); // nothing lost until the TL chooses
  act(() => result.current.loadNewer());
  expect(result.current.content).toBe("Their rules");
  expect(result.current.conflict).toBeNull();
});

test("a 422 keeps the local edit and lists the problems", async () => {
  const { result } = await loaded("prompt_tickets");
  const broken = (SEED_SETTINGS.prompt_tickets as string).replace("{{epic}}", "");
  act(() => result.current.setContent(broken));
  await act(async () => void (await result.current.save("Dana", "")));
  expect(result.current.problems).toEqual([{ field: "content", message: "required placeholder {{epic}} is missing" }]);
  expect(result.current.content).toBe(broken);
  expect(result.current.active?.version).toBe(1);
});

test("restore creates a new active version", async () => {
  const { result, fake } = await loaded("rules");
  fake.saveSettingElsewhere("rules", "v2 rules");
  await act(async () => void (await result.current.save("Dana", ""))); // stale: adopt v2 via conflict
  act(() => result.current.loadNewer());
  await act(async () => void (await result.current.restore(1, "Lee")));
  expect(result.current.active).toMatchObject({ version: 3, author: "Lee", note: "Restored version 1", content: SEED_SETTINGS.rules });
});
