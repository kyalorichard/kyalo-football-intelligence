import { test, expect } from "@playwright/test";

test("administrator workspaces load progressively and retain access", async ({ page }) => {
  const email = process.env.KFI_DEV_E2E_ADMIN_EMAIL;
  const password = process.env.KFI_DEV_E2E_ADMIN_PASSWORD;
  if (!email || !password) throw new Error("KFI_DEV_E2E_ADMIN_EMAIL and KFI_DEV_E2E_ADMIN_PASSWORD are required.");

  const apiRequests: string[] = [];
  let summaryRequests = 0;
  page.on("request", request => {
    const url = request.url();
    if (!url.includes("/v1/admin/")) return;
    apiRequests.push(url);
    if (url.includes("/v1/admin/summary")) summaryRequests += 1;
  });

  await page.goto("/login");
  await page.getByLabel("Email address").fill(email);
  await page.locator('input[type="password"]').fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/predictions(?:\?|$)/);

  await page.goto("/admin");
  await expect(page.getByText("Signed in with administrator permissions")).toBeVisible();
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
