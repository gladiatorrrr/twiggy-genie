import { expect, test, type Page } from "@playwright/test";

import { mockBackend } from "./mock";

const tab = (page: Page, name: string) => page.getByRole("navigation", { name: "Main" }).getByRole("link", { name });
const save = async (page: Page, name: string, project: string) => {
  if (process.env.SCREENSHOTS) await page.screenshot({ path: `../docs/images/${name}-${project}.png` });
};
const fits = (page: Page) => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth);
const asked = async (page: Page, tap: () => Promise<void>) => {
  const request = page.waitForRequest("**/api/genie/chat");
  await tap();
  return (await request).postDataJSON().message;
};

test("home: real dishes, a tap asks Genie, and the browser's Back does not ask again", async ({ page }, info) => {
  let turns = 0;
  page.on("request", (request) => void (request.url().endsWith("/api/genie/chat") && turns++));
  await mockBackend(page, { signedIn: true, orders: true });
  await page.goto("/");
  await expect(page).toHaveURL(/\/home$/);
  await expect(page.getByRole("heading", { name: "Restaurants near you" })).toBeAttached();
  await expect(page.getByRole("button", { name: "Biryani", exact: true })).toHaveCount(0); // none in Bengaluru
  expect(await fits(page)).toBe(true);
  await page.evaluate(() => document.fonts.ready);
  await save(page, "home", info.project.name);
  await page.getByRole("heading", { name: "In the spotlight" }).evaluate((el) => el.scrollIntoView());
  await save(page, "home-food", info.project.name);

  const add = page.getByRole("group", { name: "Top rated dishes" }).getByRole("button", { name: /^Add/ }).first();
  expect(await asked(page, () => add.click())).toMatch(/^add D\d{4}$/);
  await expect(page).toHaveURL(/\/chat$/);
  await expect(page.locator(".turn")).toHaveCount(1);
  await page.reload();
  await expect(page.locator(".turn")).toHaveCount(1);
  await page.goBack();
  await expect(page).toHaveURL(/\/home$/);
  await page.goForward();
  await expect(page.locator(".turn")).toHaveCount(1);
  expect(turns).toBe(1); // a reload, Back and Forward sent nothing

  await tab(page, "Home").click();
  expect(await asked(page, () => page.getByRole("button", { name: "Chinese", exact: true }).click())).toBe("Show me the best Chinese dishes");
  await tab(page, "Home").click();
  await expect(page.getByRole("button", { name: /^add D/ })).toBeVisible(); // the first chat is kept
});

test("tabs: reachable on every screen, and never on top of the message box or the cart", async ({ page }, info) => {
  const mobile = info.project.name === "mobile";
  await mockBackend(page, { signedIn: true, orders: true });
  await page.goto("/home");
  for (const [name, path] of [["Genie", "/chat"], ["Orders", "/orders"], ["Profile", "/profile"], ["Home", "/home"]]) {
    await tab(page, name).click();
    await expect(page).toHaveURL(new RegExp(`${path}$`));
    await expect(tab(page, name)).toHaveAttribute("aria-current", "page");
    await expect(tab(page, name)).toBeInViewport({ ratio: 1 });
    expect(await fits(page)).toBe(true);
  }
  if (process.env.SPEECH_SHOT)
    for (const name of ["Orders", "Profile"]) {
      await tab(page, name).click();
      await page.waitForTimeout(400);
      await page.screenshot({ path: `${process.env.SPEECH_SHOT}-${name}-${info.project.name}.png` });
    }
  const box = (await page.getByRole("navigation", { name: "Main" }).boundingBox())!;
  if (mobile) expect(box.y + box.height).toBeCloseTo(page.viewportSize()!.height, 0);
  else expect(box.y).toBeLessThan(30);

  await tab(page, "Genie").click();
  await expect(page.getByText("Genie searches Twiggy for you")).toBeVisible();
  const send = (await page.getByRole("button", { name: "Send" }).boundingBox())!;
  if (mobile) {
    expect(send.y + send.height).toBeLessThan(box.y);
    await page.getByRole("button", { name: /^Cart/ }).click();
    await page.getByRole("button", { name: "Close cart" }).click({ timeout: 5000 }); // not covered
  }
});

test("no badge is ever cut off, and New chat stays on one line", async ({ page }, info) => {
  await mockBackend(page, { signedIn: true });
  await page.goto("/chat");
  await page.getByLabel("Message to Genie").fill("allergic to diary milk suggest me something");
  await page.getByLabel("Message to Genie").press("Enter");
  await expect(page.getByRole("button", { name: /This chat: no dairy/ })).toBeVisible();
  for (const width of info.project.name === "mobile" ? [375] : [1440, 1280, 1239, 1024, 768]) {
    await page.setViewportSize({ width, height: 800 });
    const badges = page.getByRole("group", { name: "Your diet and allergies" });
    for (const badge of await badges.getByRole("button").all()) await expect(badge).toBeInViewport({ ratio: 1 });
    expect(await badges.evaluate((el) => el.scrollWidth <= el.clientWidth), `badges at ${width}`).toBe(true);
    expect((await page.getByRole("button", { name: "New chat" }).boundingBox())!.height).toBeLessThan(45);
    expect(await fits(page)).toBe(true);
  }
  if (process.env.SPEECH_SHOT) await page.setViewportSize({ width: info.project.name === "mobile" ? 375 : 1440, height: 800 });
  if (process.env.SPEECH_SHOT) await page.screenshot({ path: `${process.env.SPEECH_SHOT}-badges-${info.project.name}.png` });
});

test("white text on the header and banners passes WCAG AA", async ({ page }) => {
  await mockBackend(page, { signedIn: true, orders: true });
  await page.goto("/home");
  await expect(page.locator(".banner")).toHaveCount(3 + Number(await page.locator(".banner-voice").count()));
  const texts = [".home-hero h1", ".home-hero p", ".location strong", ".location small", ...(["usual", "safe", "budget", "voice"].flatMap((b) => [`.banner-${b} h2`, `.banner-${b} p`]))];
  // The text is hidden, then the worst (lightest) pixel behind each line of it is measured.
  await page.addStyleTag({ content: "*{animation:none!important;transition:none!important} .tab,.home-hero h1,.home-hero p,.location *,.banner h2,.banner p{color:transparent!important} .banner-track{flex-wrap:wrap}" });
  if (page.viewportSize()!.width >= 1024) texts.push(".tab:not(.active) span");
  for (const selector of texts) {
    for (const element of await page.locator(selector).all()) {
      await element.scrollIntoViewIfNeeded();
      const image = (await element.screenshot({ animations: "disabled" })).toString("base64");
      const worst = await page.evaluate(async (data) => {
        const bitmap = await createImageBitmap(await (await fetch(`data:image/png;base64,${data}`)).blob());
        const canvas = new OffscreenCanvas(bitmap.width, bitmap.height).getContext("2d")!;
        canvas.drawImage(bitmap, 0, 0);
        const { data: pixels } = canvas.getImageData(0, 0, bitmap.width, bitmap.height);
        const part = (v: number) => (v / 255 <= 0.04045 ? v / 255 / 12.92 : ((v / 255 + 0.055) / 1.055) ** 2.4);
        let lightest = 0;
        for (let i = 0; i < pixels.length; i += 4)
          lightest = Math.max(lightest, 0.2126 * part(pixels[i]) + 0.7152 * part(pixels[i + 1]) + 0.0722 * part(pixels[i + 2]));
        return 1.05 / (lightest + 0.05);
      }, image);
      expect(worst, `${selector} contrast`).toBeGreaterThanOrEqual(4.5);
    }
  }
});

test("less motion: the banners stay still", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await mockBackend(page, { signedIn: true });
  await page.goto("/home");
  await expect(page.getByRole("button", { name: "Move ideas automatically" })).toBeAttached();
});
