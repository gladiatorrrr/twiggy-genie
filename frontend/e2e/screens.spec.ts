import { expect, test, type Page } from "@playwright/test";

import { mockBackend } from "./mock";

/**
 * Every screen with recorded Genie turns (no LLM calls). With SCREENSHOTS=1 the images are
 * saved to docs/images/ for the README:  SCREENSHOTS=1 npx playwright test screens
 */
const save = async (page: Page, name: string, project: string) => {
  if (!process.env.SCREENSHOTS) return;
  await page.screenshot({ path: `../docs/images/${name}-${project}.png` });
};

async function ask(page: Page, text: string) {
  const input = page.getByLabel("Message to Genie");
  await input.fill(text);
  await input.press("Enter");
}

test("landing page", async ({ page }, info) => {
  await mockBackend(page);
  await page.goto("/login");
  await expect(page.getByRole("heading", { name: "Try instantly" })).toBeVisible();
  await save(page, "landing", info.project.name);
});

test("results: Genie's pick is first and Show more works with the keyboard", async ({ page }) => {
  await mockBackend(page, { signedIn: true });
  await page.goto("/chat");
  await ask(page, "Fried rice, you choose");
  const results = page.getByRole("region", { name: "Search results" });
  const cards = results.getByRole("article");
  await expect(cards).toHaveCount(8);
  await expect(cards.first()).toHaveAccessibleName("Egg Fried Rice (Special)");
  await expect(cards.first().getByText("Genie's pick")).toBeVisible();
  await expect(results.getByText("Genie's pick")).toHaveCount(1);

  await results.getByRole("button", { name: "Show 1 more" }).focus();
  await page.keyboard.press("Enter");
  await expect(cards).toHaveCount(9);
  const fewer = results.getByRole("button", { name: "Show fewer" });
  await expect(fewer).toBeFocused();
  await expect(fewer).toHaveAttribute("aria-expanded", "true");
  await page.keyboard.press("Space");
  await expect(cards).toHaveCount(8);
});

test("chat: results, menu, cart, checkout, second check and tracking", async ({ page }, info) => {
  const mobile = info.project.name === "mobile";
  await mockBackend(page, { signedIn: true });
  await page.goto("/chat");
  await expect(page.getByRole("heading", { name: /What are you hungry for/ })).toBeVisible();
  await save(page, "chat-empty", info.project.name);

  await ask(page, "Fried rice for dinner please");
  const results = page.getByRole("region", { name: "Search results" });
  await expect(results.getByRole("article").first()).toBeVisible();
  await expect(results.getByRole("img", { name: "Contains egg" }).first()).toBeVisible();
  await expect(results.getByText("Allergen info comes from restaurant tags.")).toBeVisible();
  await save(page, "results", info.project.name);

  await ask(page, "Show me the Royal Co 19 menu");
  const menu = page.getByRole("region", { name: "Menu" });
  await expect(menu.getByText(/blocked for your diet or allergies/)).toBeVisible();
  await expect(menu.getByText(/Contains dairy/).first()).toBeVisible();
  await menu.getByText(/blocked for your diet or allergies/).scrollIntoViewIfNeeded();
  await save(page, "menu-blocked", info.project.name);

  // "Add" sends a chat message; Genie and the gate decide.
  const chat = page.waitForRequest("**/api/genie/chat");
  await results.getByRole("button", { name: "Add Egg Fried Rice (Large)" }).first().click();
  expect((await chat).postDataJSON().message).toBe("add D0464");
  await expect(page.getByLabel(/Cart, 3 items/)).toBeAttached();
  if (mobile) {
    await page.getByRole("button", { name: /Cart, 3 items/ }).click();
    await expect(page.getByRole("complementary", { name: "Your cart" })).toBeInViewport();
    await page.waitForTimeout(400);
  }
  await save(page, "cart", info.project.name);
  if (mobile) await page.getByRole("button", { name: "Close cart" }).click();

  await ask(page, "Show me the order preview");
  const preview = page.getByRole("region", { name: "Order preview" });
  await expect(preview.getByRole("button", { name: "Confirm order" })).toBeEnabled();
  await preview.scrollIntoViewIfNeeded();
  await save(page, "checkout", info.project.name);

  await preview.getByRole("button", { name: "Confirm order" }).click();
  const confirm = page.getByRole("region", { name: "Second confirmation" });
  await expect(confirm).toContainText("over your budget");
  await confirm.scrollIntoViewIfNeeded();
  await save(page, "second-check", info.project.name);

  await confirm.getByRole("button", { name: /Yes, place it/ }).click();
  const order = page.getByRole("region", { name: "Order tracking" });
  await expect(order.getByText("Live", { exact: true })).toBeVisible();
  await expect(order).toContainText("Out for delivery");
  await page.locator(".trace").last().locator("summary").click();
  await order.scrollIntoViewIfNeeded();
  await save(page, "tracking", info.project.name);
});

test("read replies aloud: the toggle fits, works with the keyboard and speaks the preview", async ({ page }) => {
  await page.addInitScript(() => {
    const said: string[] = [];
    const fake = { getVoices: () => [], speak: (u: SpeechSynthesisUtterance) => said.push(u.text), cancel: () => undefined };
    Object.defineProperty(window, "speechSynthesis", { value: fake });
    Object.assign(window, { said });
  });
  const said = () => page.evaluate(() => (window as unknown as { said: string[] }).said.join(" "));
  await mockBackend(page, { signedIn: true });
  await page.goto("/chat");
  const toggle = page.getByRole("button", { name: "Read replies aloud" });
  await expect(toggle).toHaveAttribute("aria-pressed", "false");
  await expect(toggle).toBeInViewport({ ratio: 1 });
  await expect(page.getByRole("button", { name: "Send" })).toBeInViewport({ ratio: 1 });
  await toggle.focus();
  await page.keyboard.press("Space");
  await expect(toggle).toHaveAttribute("aria-pressed", "true");

  await ask(page, "Show me the order preview");
  await expect.poll(said).toContain("Total 915 rupees. Arrives in about 42 minutes. Say or type yes to confirm.");
  if (process.env.SPEECH_SHOT) await page.screenshot({ path: `${process.env.SPEECH_SHOT}-${test.info().project.name}.png` });
});
