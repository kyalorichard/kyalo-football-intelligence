import { defineConfig } from "@playwright/test";

const baseURL = process.env.KFI_DEV_E2E_BASE_URL;
if (!baseURL) throw new Error("KFI_DEV_E2E_BASE_URL is required.");

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 1 : 0,
  reporter: "list",
  use: {
    baseURL,
    browserName: "chromium",
    headless: true,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    video: "retain-on-failure",
  },
  timeout: 60_000,
  expect: { timeout: 15_000 },
});
