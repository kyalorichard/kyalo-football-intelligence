import { defineConfig, test as base } from "@playwright/test";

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
    headless: true,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    video: "retain-on-failure",
  },
  timeout: 60_000,
  expect: { timeout: 15_000 },
});
import { test as base } from "@playwright/test";

base.beforeEach(async ({ page }) => {
  const secret = process.env.KFI_DEV_VERCEL_BYPASS_SECRET;
  if (!secret) return;
  const previewOrigin = parsedBaseURL.origin;
  // Scope the Vercel bypass header to requests for the protected preview only.
  // Sending it globally causes CORS preflights to third-party fonts and the
  // Render API, which do not need or accept this Vercel-specific header.
  await page.route(`${previewOrigin}/**`, async route => {
    const headers = { ...route.request().headers(), "x-vercel-protection-bypass": secret };
    await route.continue({ headers });
  });
});

