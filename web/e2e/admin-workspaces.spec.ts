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
  // Apply the protection bypass only to the protected Vercel preview host.
  // Never leak this Vercel-specific header to the Render API or font/CDN hosts.
  await page.route(`${previewOrigin}/**`, async route => {
    const headers = { ...route.request().headers(), "x-vercel-protection-bypass": secret };
    await route.continue({ headers });
  });
});

test("administrator workspaces load progressively and retain access", async ({ page }) => {
  const email = process.env.KFI_DEV_E2E_ADMIN_EMAIL;
  const password = process.env.KFI_DEV_E2E_ADMIN_PASSWORD;
  if (!email || !password) throw new Error("KFI_DEV_E2E_ADMIN_EMAIL and KFI_DEV_E2E_ADMIN_PASSWORD are required.");

  const apiRequests: string[] = [];
  const adminResponses: string[] = [];
  const browserErrors: string[] = [];
  let summaryRequests = 0;
  page.on("console", message => { if (message.type() === "error") browserErrors.push(message.text()); });
  page.on("pageerror", error => browserErrors.push(error.message));
  page.on("response", response => {
    if (response.url().includes("/v1/admin/")) adminResponses.push(`${response.status()} ${response.url()}`);
  });
  page.on("request", request => {
    const url = request.url();
    if (!url.includes("/v1/admin/")) return;
    apiRequests.push(url);
    if (url.includes("/v1/admin/summary")) summaryRequests += 1;
  });

  await page.goto("/login");
  await page.getByLabel("Email address").fill(email);
  const passwordField = page.locator('input[type="password"]');
  try {
    await passwordField.waitFor({ state: "visible", timeout: 10_000 });
  } catch {
    const diagnostics = await page.locator("input").evaluateAll(inputs =>
      inputs.map(input => ({
        type: (input as HTMLInputElement).type,
        name: (input as HTMLInputElement).name,
        id: (input as HTMLInputElement).id,
        autocomplete: (input as HTMLInputElement).autocomplete,
        outerHTML: input.outerHTML,
      }))
    );
    console.error("Login page diagnostics", {
      url: page.url(),
      title: await page.title(),
      inputs: diagnostics,
      bodyText: (await page.locator("body").innerText()).slice(0, 3000),
    });
    await page.screenshot({ path: "test-results/login-password-field-missing.png", fullPage: true });
    throw new Error("Password input was not visible on the deployed login page. See login diagnostics and screenshot.");
  }
  await passwordField.fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/predictions(?:\?|$)/);

  await page.goto("/admin");
  try {
    await expect(page.getByText("Signed in with administrator permissions")).toBeVisible({ timeout: 20_000 });
  } catch (error) {
    console.error("Admin page diagnostics", {
      url: page.url(),
      bodyText: (await page.locator("body").innerText()).slice(0, 6000),
      adminResponses,
      browserErrors,
    });
    await page.screenshot({ path: "test-results/admin-page-diagnostics.png", fullPage: true });
    throw error;
  }
  await expect(page.getByText("super admin", { exact: true })).toBeVisible();
  await expect(page.getByRole("tab", { name: "Overview" })).toHaveAttribute("aria-selected", "true");

  // The overview should not eagerly fan out to every administrator endpoint.
  await expect.poll(() => summaryRequests).toBe(1);
  expect(apiRequests.some(url => /\/v1\/admin\/(operations|model-intelligence|customers|payments|audit-log)/.test(url))).toBe(false);

  await page.getByRole("tab", { name: "Platform operations" }).click();
  await expect.poll(() => apiRequests.some(url => url.includes("/v1/admin/operations"))).toBe(true);
  await expect.poll(() => apiRequests.some(url => url.includes("/v1/admin/football-integrity"))).toBe(true);

  await page.getByRole("tab", { name: "Model governance" }).click();
  await expect.poll(() => apiRequests.some(url => url.includes("/v1/admin/model-intelligence"))).toBe(true);
  await expect.poll(() => apiRequests.some(url => url.includes("/v1/admin/model-monitoring"))).toBe(true);

  // Returning to an already verified session should reuse the cached summary.
  await page.getByRole("tab", { name: "Overview" }).click();
  await expect(page.getByRole("tab", { name: "Overview" })).toHaveAttribute("aria-selected", "true");
  expect(summaryRequests).toBe(1);

  // Commercial workspace has its own tablist and should load invoices on demand.
  const commercialTabs = page.locator(".adminCommercial [role='tablist']");
  await expect(commercialTabs.getByRole("tab", { name: "Advertiser invoices" })).toBeVisible();
  await expect.poll(() => apiRequests.some(url => url.includes("/v1/admin/advertiser-invoices"))).toBe(true);
  await commercialTabs.getByRole("tab", { name: "Revenue reports" }).click();
  await expect.poll(() => apiRequests.some(url => url.includes("/v1/admin/revenue"))).toBe(true);
  await commercialTabs.getByRole("tab", { name: "Support desk" }).click();
  await expect.poll(() => apiRequests.some(url => url.includes("/v1/admin/support/tickets"))).toBe(true);
});
