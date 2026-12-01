// Runs before every test file. Like the backend's conftest.py, it makes real
// network access impossible: any fetch that a test did not route to the fake
// API (src/test/fakeApi.ts) fails loudly.

import { cleanup } from "@testing-library/react";
import { afterEach, beforeEach } from "vitest";
import { timing } from "../timing";

export const NETWORK_DISABLED = "network disabled in tests";

const blockedFetch: typeof fetch = (input) => {
  const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
  return Promise.reject(new Error(`${NETWORK_DISABLED}: ${url}`));
};

beforeEach(() => {
  globalThis.fetch = blockedFetch;
  // Fast timings so flow tests run on real timers; hook tests use fake timers.
  timing.autosaveMs = 20;
  timing.pollMs = 10;
});

afterEach(() => {
  cleanup();
  window.history.replaceState(null, "", "/");
});
