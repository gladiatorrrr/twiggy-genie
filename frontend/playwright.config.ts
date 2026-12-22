import { defineConfig, devices } from "@playwright/test";

// BASE_URL: the web app to test, e.g. http://localhost:5173 or the Vercel URL.
// The test talks to the real Genie, so it uses LLM quota: run it on purpose, not in every check.
export default defineConfig({
  testDir: "e2e",
  timeout: 240_000,
  expect: { timeout: 120_000 },
  retries: 0,
  use: {
    baseURL: process.env.BASE_URL ?? "http://localhost:5173",
    trace: "retain-on-failure",
  },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"] } },
    { name: "mobile", use: { ...devices["Pixel 7"] } },
  ],
});
