import { test, expect } from "@playwright/test";

const blockedApiOrigins = new WeakMap<object, string[]>();
const stagingApiRequests = new WeakMap<object, number>();

test.beforeEach(async ({ page }) => {
  const baseURL = process.env.KFI_DEV_E2E_BASE_URL?.trim();
  const stagingApiURL = process.env.KFI_STAGING_API_URL?.trim();
  if (!baseURL || !stagingApiURL) {
    throw new Error("KFI_DEV_E2E_BASE_URL and KFI_STAGING_API_URL are required for isolated browser acceptance.");
  }
  const previewOrigin = new URL(baseURL).origin;
  const stagingApiOrigin = new URL(stagingApiURL).origin;
  const secret = process.env.KFI_DEV_VERCEL_BYPASS_SECRET;
  const blocked: string[] = [];
  blockedApiOrigins.set(page, blocked);
  stagingApiRequests.set(page, 0);

  // One route enforces API isolation and scopes the Vercel bypass to Preview only.
  await page.route("**/*", async route => {
    const url = new URL(route.request().url());
    if (url.hostname.endsWith(".onrender.com")) {
      if (url.origin !== stagingApiOrigin) {
        blocked.push(url.origin);
        await route.abort();
        return;
      }
      stagingApiRequests.set(page, (stagingApiRequests.get(page) ?? 0) + 1);
    }
    const headers = { ...route.request().headers() };
    if (secret && url.origin === previewOrigin) {
      headers["x-vercel-protection-bypass"] = secret;
    }
    await route.continue({ headers });
  });
});

test.afterEach(async ({ page }) => {
  expect(blockedApiOrigins.get(page) ?? []).toEqual([]);
});

test.beforeEach(async ({ page }) => {
  const secret = process.env.KFI_DEV_VERCEL_BYPASS_SECRET;
  const baseURL = process.env.KFI_DEV_E2E_BASE_URL?.trim();
  if (!secret || !baseURL) return;
  const previewOrigin = new URL(baseURL).origin;
  await page.route(previewOrigin + "/**", async route => {
    const headers = { ...route.request().headers(), "x-vercel-protection-bypass": secret };
    await route.continue({ headers });
  });
});

test("public homepage exposes the main football journeys", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("See the match");
  await expect(page.getByRole("link", { name: /Explore fixtures/i })).toBeVisible();
  await expect(page.getByRole("link", { name: /Open prediction centre/i })).toBeVisible();
});

test("fixture centre renders searchable filters and a result state", async ({ page }) => {
  await page.goto("/fixtures");
  await expect(page.getByRole("heading", { name: "Discover fixtures" })).toBeVisible();
  await expect(page.getByLabel("Team or club")).toBeVisible();
  await expect(page.getByLabel("Country")).toBeVisible();
  await expect(page.getByLabel("Competition")).toBeVisible();
  await expect(page.getByLabel("Season")).toBeVisible();
  await expect(page.getByLabel("Status")).toBeVisible();
  await expect(page.locator("body")).not.toContainText("Application error");
});

test("prediction centre renders market filters and honest empty or data states", async ({ page }) => {
  await page.goto("/predictions");
  await expect(page.getByRole("heading", { name: "Latest predictions" })).toBeVisible();
  await expect(page.getByLabel("Search teams or competitions")).toBeVisible();
  await expect(page.getByLabel("Prediction market")).toBeVisible();
  await expect(page.locator("body")).not.toContainText("Application error");
});

test("homepage and fixture centre remain usable at a narrow mobile viewport", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  const homeOverflow = await page.evaluate(() =>
    document.documentElement.scrollWidth > document.documentElement.clientWidth
  );
  expect(homeOverflow).toBe(false);

  await page.goto("/fixtures");
  await expect(page.getByRole("heading", { name: "Discover fixtures" })).toBeVisible();
  const fixtureOverflow = await page.evaluate(() =>
    document.documentElement.scrollWidth > document.documentElement.clientWidth
  );
  expect(fixtureOverflow).toBe(false);
});
