import { expect, test } from "@playwright/test";

/** The marketing site (web-app), served by the second webServer in playwright.config.ts. */
const SITE = "http://localhost:5199";
const ENGLISH = ["/", "/platform", "/platform/gateway", "/solutions/security-teams", "/pricing", "/security", "/integrations", "/compare", "/engineering", "/contact", "/privacy", "/404"];
const FRENCH = ["/fr", "/fr/platform", "/fr/pricing", "/fr/security", "/fr/integrations", "/fr/contact", "/fr/404"];
const WIDTHS = [320, 390, 768, 1280];

for (const width of WIDTHS) {
  test(`no page overflows or fails at ${width}px`, async ({ browser }) => {
    test.setTimeout(120_000);
    const page = await (await browser.newContext({ viewport: { width, height: 800 } })).newPage();
    const errors: string[] = [];
    page.on("pageerror", (error) => errors.push(`${page.url()}: ${error.message}`));
    const wider: string[] = [];
    for (const path of [...ENGLISH, ...FRENCH]) {
      await page.goto(SITE + path);
      await expect(page.locator("h1")).toHaveCount(1);
      const scrollWidth = await page.evaluate(() => document.documentElement.scrollWidth);
      if (scrollWidth > width) wider.push(`${path} is ${scrollWidth}px wide`);
    }
    expect(wider).toEqual([]);
    expect(errors).toEqual([]);
  });
}

test("on a phone the menu opens, and its links work", async ({ browser }) => {
  const page = await (await browser.newContext({ viewport: { width: 390, height: 800 } })).newPage();
  await page.goto(SITE + "/");
  await page.locator("header").getByText("Menu", { exact: true }).click();
  await page.locator("header").getByRole("link", { name: "Pricing" }).filter({ visible: true }).click();
  await expect(page).toHaveURL(/\/pricing$/);
});

test("the language link opens the same page in the other language", async ({ page }) => {
  await page.goto(SITE + "/pricing");
  await page.locator("header").getByRole("link", { name: "Français" }).click();
  await expect(page).toHaveURL(/\/fr\/pricing$/);
  await expect(page.locator("html")).toHaveAttribute("lang", "fr");
  await expect(page).toHaveTitle("Tarifs | OpenProxyAI, passerelle LLM");
  await page.locator("header").getByRole("link", { name: "English" }).click();
  await expect(page).toHaveURL(/5199\/pricing$/);
});

test("the page's behaviour runs: the audience buttons on the home page switch", async ({ page }) => {
  await page.goto(SITE + "/");
  const apps = page.getByRole("button", { name: "Apps", exact: true }).first();
  await expect(apps).toHaveAttribute("aria-pressed", "false");
  await apps.click();
  await expect(apps).toHaveAttribute("aria-pressed", "true");
});

test("the contact form writes the visitor's message into an email, and sends nothing itself", async ({ page }) => {
  await page.goto(SITE + "/contact");
  const posts: string[] = [];
  page.on("request", (request) => request.method() === "POST" && posts.push(request.url()));
  await page.getByLabel("Name").fill("Sample Person");
  await page.getByLabel("Work email").fill("sample@example.com");
  await page.getByLabel("Message").fill("Hello & goodbye");
  await expect(page.locator('a[href^="mailto:support@openproxyai.com?"]')).toHaveAttribute("href", /body=Hello%20%26%20goodbye/);
  expect(posts).toEqual([]);
});
