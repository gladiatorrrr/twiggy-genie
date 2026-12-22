import { expect, test } from "@playwright/test";

/**
 * Log in -> ask -> preview -> confirm -> tracking, in a real browser against a real backend and
 * the real model. Uses LLM quota (about 4 to 6 requests), so it runs only with LIVE=1:
 *   LIVE=1 BASE_URL=http://localhost:5173 npx playwright test smoke --project=desktop
 *   LIVE=1 BASE_URL=https://<your-app>.vercel.app npx playwright test smoke
 * It checks what the UI shows, not the model's wording.
 */
test("a guest orders a dosa through Genie and sees it tracked @live", async ({ page }, testInfo) => {
  await page.goto("/login");
  await expect(page.getByRole("heading", { name: "Try instantly" })).toBeVisible();

  // A fresh guest account: veg, Bengaluru, budget ₹500, so tests never share a cart.
  const tryForm = page.locator("form", { has: page.getByRole("heading", { name: "Try instantly" }) });
  await tryForm.getByText("Vegetarian").click();
  await tryForm.getByLabel("City").selectOption("Bengaluru");
  await tryForm.getByLabel("Budget (₹)").fill("500");
  await tryForm.getByRole("button", { name: /Start chatting/ }).click();
  await expect(page.getByRole("heading", { name: /What are you hungry for/ })).toBeVisible();

  const input = page.getByLabel("Message to Genie");
  await input.fill("Add one Mysore Masala Dosa [D0001] to my cart and show me the order preview.");
  await input.press("Enter");

  // Genie works through the tools, then shows the preview card with a live Confirm button.
  const preview = page.getByRole("region", { name: "Order preview" }).last();
  await expect(preview).toBeVisible();
  await expect(preview).toContainText("Mysore Masala Dosa");
  await expect(page.locator(".trace").last()).toContainText("preview_order");
  const confirm = preview.getByRole("button", { name: "Confirm order" });
  await expect(confirm).toBeEnabled();
  await confirm.click(); // sends "yes": Genie's code gate decides

  // The order is placed and tracked live in the chat.
  const order = page.getByRole("region", { name: "Order tracking" });
  await expect(order).toBeVisible();
  await expect(order).toContainText(/Order placed|Restaurant accepted|Being prepared/);
  await expect(order.getByText("Live", { exact: true })).toBeVisible(); // the status stream is open
  await expect(page.getByLabel(/Cart, 0 items/)).toBeAttached();
  await page.screenshot({ path: testInfo.outputPath("ordered.png"), fullPage: true });
});
