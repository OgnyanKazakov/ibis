// Delays used by the UI. Mutable so tests can shorten them (see src/test/setup.ts).
export const timing = {
  /** Autosave fires this long after the last edit (spec: within 2 seconds). */
  autosaveMs: 1000,
  /** Run progress is polled at this interval while a run executes. */
  pollMs: 1000,
};
