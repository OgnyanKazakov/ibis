import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// Development: `npm run dev` serves the UI on :5173 and forwards /api to the
// backend on :8000, so the browser only ever talks to one origin.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: { "/api": "http://localhost:8000" },
  },
  build: { outDir: "dist", sourcemap: true },
  test: {
    environment: "jsdom",
    include: ["src/**/*.test.{ts,tsx}"], // Playwright specs live in e2e/ and run with `npm run e2e`
    setupFiles: ["src/test/setup.ts"],
    restoreMocks: true,
  },
});
