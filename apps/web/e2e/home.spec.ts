import { expect, test } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

test("home page presents the FDIQ product introduction", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: /turn a complex problem/i })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Main navigation" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Sign in" }).first()).toBeVisible();
  const accessibility = await new AxeBuilder({ page }).analyze();
  expect(accessibility.violations).toEqual([]);
});

const seededAccounts = [
  { username: "customer", password: "Customer123!", heading: "Your requirements" },
  { username: "fde", password: "Fde123456!", heading: "Your FDE profile" },
  { username: "expert", password: "Expert123!", heading: "Expert review queue" },
  { username: "admin", password: "Admin123456!", heading: "Platform overview" },
];

for (const account of seededAccounts) {
  test(`signs in the seeded ${account.username} role`, async ({ page }) => {
    await page.goto("/");
    await page.getByRole("button", { name: "Sign in" }).first().click();
    await page.locator("#username").fill(account.username);
    await page.locator("#password").fill(account.password);
    await page.locator("#kc-login").click();
    await expect(page).toHaveURL(/localhost:3000/);
    await expect(page.getByRole("heading", { name: account.heading })).toBeVisible();

    const accessibility = await new AxeBuilder({ page }).analyze();
    expect(accessibility.violations).toEqual([]);
  });
}
