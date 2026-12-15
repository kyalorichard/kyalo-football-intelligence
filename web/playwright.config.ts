import { defineConfig } from "@playwright/test";

const baseURL = process.env.KFI_DEV_E2E_BASE_URL?.trim();
if (!baseURL) throw new Error("KFI_DEV_E2E_BASE_URL is required.");

let parsedBaseURL: URL;
try {
  parsedBaseURL = new URL(baseURL);
} catch {
  throw new Error("KFI_DEV_E2E_BASE_URL must be an absolute URL, including https:// and the development hostname.");
}
if (parsedBaseURL.protocol !== "https:" && parsedBaseURL.protocol !== "http:") {
  throw new Error("KFI_DEV_E2E_BASE_URL must use http:// or https://.");
}

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 1 : 0,
  reporter: "list",
  use: {
    baseURL: parsedBaseURL.toString(),
    browserName: "chromium",
    extraHTTPHeaders: process.env.KFI_DEV_VERCEL_BYPASS_SECRET
      ? { "x-vercel-protection-bypass": process.env.KFI_DEV_VERCEL_BYPASS_SECRET }
      : {},
    headless: true,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    video: "retain-on-failure",
  },
  timeout: 60_000,
  expect: { timeout: 15_000 },
});
