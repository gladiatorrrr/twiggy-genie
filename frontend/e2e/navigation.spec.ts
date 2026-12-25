import { expect, test, type Page } from "@playwright/test";

import { mockBackend } from "./mock";

const home = (page: Page) => page.getByRole("heading", { name: /What are you hungry for/ });
const menu = async (page: Page, item: string) => {
  await page.getByRole("button", { name: /Account menu/ }).click();
  await page.getByRole("menuitem", { name: item }).click();
};
const back = (page: Page) => page.getByRole("button", { name: "Back", exact: true });
async function ask(page: Page, text: string) {
  await page.getByLabel("Message to Genie").fill(text);
  await page.getByLabel("Message to Genie").press("Enter");
  await expect(page.getByPlaceholder(/Ask Genie/)).toBeVisible();
}

test("Back and the browser's button follow the same path, with no loop", async ({ page }) => {
  await mockBackend(page, { signedIn: true, orders: true });
  await page.goto("/chat");
  await menu(page, "Profile");
  await expect(back(page)).toBeInViewport({ ratio: 1 });
  await menu(page, "Orders");
  await page.getByRole("link", { name: /Royal Co 19/ }).click();
  await expect(page).toHaveURL(/\/orders\/.+/);
  await back(page).click();
  await expect(page).toHaveURL(/\/orders$/);
  await page.goBack();
  await expect(page).toHaveURL(/\/profile$/);
  await back(page).click();
  await expect(page).toHaveURL(/\/chat$/);
  await expect(home(page)).toBeVisible();
  await page.goForward();
  await expect(page).toHaveURL(/\/profile$/);
});

test("a page opened directly still has a way back", async ({ page }) => {
  await mockBackend(page, { signedIn: true, orders: true });
  await page.goto("/orders/7c1d2e9a-4b5f-4c3d-9e8f-1a2b3c4d5e6f");
  await back(page).click();
  await expect(page).toHaveURL(/\/orders$/);
  await back(page).click();
  await expect(home(page)).toBeVisible();
});

test("after signing out, no private page opens again", async ({ page }) => {
  await mockBackend(page, { signedIn: true, orders: true });
  await page.goto("/chat");
  await menu(page, "Orders");
  await menu(page, "Profile");
  await menu(page, "Sign out");
  await expect(page).toHaveURL(/\/login$/);
  for (let i = 0; i < 2; i++) {
    await page.goBack();
    await expect(page).toHaveURL(/\/login$/);
    await expect(page.getByRole("heading", { name: "Log in" })).toBeVisible();
  }
  for (const path of ["/chat", "/profile", "/orders", "/orders/x"]) {
    await page.goto(path);
    await expect(page).toHaveURL(/\/login$/);
  }
});

test("logo, badges, restaurant chip and past chats", async ({ page }) => {
  await mockBackend(page, { signedIn: true });
  await page.goto("/chat");
  await ask(page, "allergic to diary milk suggest me something");
  const badge = page.getByRole("button", { name: /This chat: no dairy/ });
  await badge.click();
  const panel = page.getByRole("dialog", { name: "What Genie checks" });
  await expect(panel).toBeInViewport({ ratio: 1 });
  if (process.env.SPEECH_SHOT) await page.waitForTimeout(500); // let the opening animation end
  if (process.env.SPEECH_SHOT) await page.screenshot({ path: `${process.env.SPEECH_SHOT}-panel-${test.info().project.name}.png` });
  await panel.getByRole("button", { name: "Remove: No dairy" }).click();
  await panel.getByRole("button", { name: "Yes, I'm not allergic to dairy" }).click();
  await expect(page.getByText("This chat no longer has that rule")).toBeVisible();
  await expect(badge).toHaveCount(0);

  await ask(page, "Fried rice");
  await page.getByRole("button", { name: "Open the menu of Royal Co 19" }).click();
  await expect(page.getByRole("region", { name: "Menu" }).getByRole("article").first()).toBeVisible();

  await menu(page, "Profile");
  await page.getByRole("link", { name: "Twiggy Genie, home" }).click();
  await expect(home(page)).toBeVisible();
  await page.getByRole("button", { name: /allergic to diary/ }).click();
  await expect(page.getByRole("region", { name: "Menu" })).toBeVisible();
});

test("the login page: sign in first, guest choices on request, nothing wider than the screen", async ({ page }) => {
  await mockBackend(page);
  await page.goto("/login");
  await expect(page.getByRole("button", { name: "Log in" })).toBeInViewport({ ratio: 1 });
  await expect(page.getByRole("link", { name: "Sign up" })).toBeInViewport({ ratio: 1 });
  await expect(page.getByLabel("City")).toBeHidden();
  if (process.env.SPEECH_SHOT) await page.screenshot({ path: `${process.env.SPEECH_SHOT}-login-${test.info().project.name}.png` });
  const guest = page.getByRole("link", { name: /Continue as guest/ });
  await guest.click();
  await expect(page.getByLabel("City")).toBeVisible();
  await page.goBack();
  await guest.click();
  // A page of its own, as wide as the screen allows, not a box beside the login form.
  const width = (await page.locator(".guest-panel").boundingBox())!.width;
  expect(width).toBeGreaterThan(Math.min(900, page.viewportSize()!.width - 40));
  if (process.env.SPEECH_SHOT) await page.screenshot({ path: `${process.env.SPEECH_SHOT}-guest-${test.info().project.name}.png` });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.getByRole("button", { name: /Start as guest/ }).click();
  await expect(home(page)).toBeVisible();
});
