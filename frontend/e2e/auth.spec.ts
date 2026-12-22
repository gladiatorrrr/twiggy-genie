import { expect, test } from "@playwright/test";

import { mockBackend } from "./mock";

test("opening the site signed out shows the login page", async ({ page }) => {
  await mockBackend(page);
  await page.goto("/");
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByRole("heading", { name: "Try instantly" })).toBeVisible();
  await page.goto("/chat");
  await expect(page).toHaveURL(/\/login$/);
});

test("sign out returns to login, and Back cannot show the chat", async ({ page }) => {
  await mockBackend(page, { signedIn: true });
  await page.goto("/");
  await expect(page).toHaveURL(/\/chat$/);
  await expect(page.getByRole("heading", { name: /What are you hungry for/ })).toBeVisible();
  // Profile pushes a history entry, so Back after signing out lands on a signed-in page.
  await page.getByRole("button", { name: /Account menu/ }).click();
  await page.getByRole("menuitem", { name: "Profile" }).click();
  await expect(page).toHaveURL(/\/profile$/);
  await page.getByRole("button", { name: /Account menu/ }).click();
  await page.getByRole("menuitem", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/login$/);
  expect(await page.evaluate(() => localStorage.getItem("twiggy-genie-token"))).toBeNull();
  await page.goBack(); // to /chat: the guard sends it back to login
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByRole("heading", { name: "Try instantly" })).toBeVisible();
  await expect(page.getByRole("heading", { name: /What are you hungry for/ })).toHaveCount(0);
});

test("an expired token signs out with a message", async ({ page }) => {
  await mockBackend(page, { signedIn: true, expired: true });
  await page.goto("/chat");
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByText("Please sign in again")).toBeVisible();
});
