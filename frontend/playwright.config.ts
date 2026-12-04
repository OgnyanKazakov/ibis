import { defineConfig, devices } from "@playwright/test";

// Browser end-to-end tests: the built UI served by the real backend process,
// with a scripted fake model and a fake Jira (backend/tests/e2e/serve_e2e.py).
// Run with `npm run e2e` (it builds the UI first). Nothing outside localhost is used.
const PORT = 4173;

export default defineConfig({
  testDir: "e2e",
  testMatch: "**/*.spec.ts",
  workers: 1, // one shared server and database for the run
  fullyParallel: false,
  timeout: 60_000,
  expect: { timeout: 10_000 },
  retries: 0,
  reporter: [["list"], ["html", { open: "never", outputFolder: "playwright-report" }]],
  outputDir: "test-results",
  use: {
    baseURL: `http://127.0.0.1:${PORT}`,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: {
    command: `../backend/.venv/bin/python ../backend/tests/e2e/serve_e2e.py --port ${PORT}`,
    url: `http://127.0.0.1:${PORT}/api/health`,
    reuseExistingServer: false,
    // SIGTERM lets the launcher stop the fake Jira and delete its temporary folder.
    gracefulShutdown: { signal: "SIGTERM", timeout: 10_000 },
    timeout: 60_000,
    stdout: "pipe",
    stderr: "pipe",
  },
});
