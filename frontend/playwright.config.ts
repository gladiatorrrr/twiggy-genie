import { defineConfig, devices } from "@playwright/test";

// BASE_URL: the web app to test, e.g. http://localhost:5173 or the Vercel URL.
// Most tests mock the backend in the browser (e2e/mock.ts). The @live test talks to the real
// Genie and uses LLM quota, so it runs only with LIVE=1.
export default defineConfig({
  testDir: "e2e",
  timeout: 240_000,
  expect: { timeout: 120_000 },
  retries: 0,
  grepInvert: process.env.LIVE ? undefined : /@live/,
  use: {
    baseURL: process.env.BASE_URL ?? "http://localhost:5173",
    trace: "retain-on-failure",
  },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } } },
    { name: "mobile", use: { ...devices["Pixel 7"], viewport: { width: 375, height: 812 } } },
  ],
});
