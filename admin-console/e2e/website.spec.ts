import { expect, test } from "@playwright/test";

/**
 * The marketing site (web-app), served by the second webServer in playwright.config.ts.
 * Guards two real bugs: the desktop nav showed on phones (an inline `display: flex` beat the `hidden` class)
 * and pushed every page to 720 px wide, and several sections used fixed grid columns that cannot fit a phone.
 */
const SITE = "http://localhost:5199";
const ENGLISH = ["/", "/product", "/security", "/providers", "/compare", "/pricing", "/no-such-page"];
const PAGES = [...ENGLISH, ...ENGLISH.map((path) => (path === "/" ? "/fr" : `/fr${path}`))];
const WIDTHS = [320, 390, 768, 1280];

for (const width of WIDTHS) {
  test(`no page overflows horizontally at ${width}px`, async ({ browser }) => {
    const page = await (await browser.newContext({ viewport: { width, height: 800 } })).newPage();
    const wider: string[] = [];
    for (const path of PAGES) {
      await page.goto(SITE + path);
      await page.locator("h1, h2").first().waitFor();
      const scrollWidth = await page.evaluate(() => document.documentElement.scrollWidth);
      if (scrollWidth > width) wider.push(`${path} is ${scrollWidth}px wide`);
    }
    expect(wider).toEqual([]);
  });
}

test("on a phone the menu is a labelled toggle that closes on Escape and on navigation", async ({ browser }) => {
  const page = await (await browser.newContext({ viewport: { width: 390, height: 800 } })).newPage();
  await page.goto(SITE + "/");

  // The desktop nav links are not shown on phones (scope to the header, the page body has its own links).
  await expect(page.locator("header").getByRole("link", { name: "Pricing" })).toBeHidden();

  const open = page.getByRole("button", { name: "Open menu" });
  await expect(open).toHaveAttribute("aria-expanded", "false");
  await open.click();
  await expect(page.getByRole("button", { name: "Close menu" })).toHaveAttribute("aria-expanded", "true");
  await expect(page.locator("#mobile-menu")).toBeVisible();

  await page.keyboard.press("Escape");
  await expect(page.locator("#mobile-menu")).toBeHidden();

  await page.getByRole("button", { name: "Open menu" }).click();
  await page.locator("#mobile-menu").getByRole("link", { name: "pricing" }).click();
  await expect(page).toHaveURL(/\/pricing$/);
  await expect(page.locator("#mobile-menu")).toBeHidden();
});

test("on a phone the home page shows the demo command and the console tour, not a cut-down version", async ({ browser }) => {
  const page = await (await browser.newContext({ viewport: { width: 390, height: 800 } })).newPage();
  await page.goto(SITE + "/");
  await expect(page.locator("#try")).toBeVisible();
  await expect(page.locator("#console").getByRole("button", { name: "Request record" })).toBeVisible();
  await expect(page.locator("#faq")).toBeVisible();
});

test("on a phone the demo panel cannot slide sideways and cut itself off", async ({ browser }) => {
  const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
  await page.goto(SITE);
  const moved = await page.getByTestId("audit-record").evaluate((record) => {
    const ancestors: Element[] = [];
    for (let element = record.parentElement; element && element !== document.body; element = element.parentElement) ancestors.push(element);
    ancestors.forEach((element) => element.scrollTo({ left: 100, behavior: "instant" }));
    return ancestors.filter((element) => element.scrollLeft !== 0).map((element) => element.className);
  });
  expect(moved).toEqual([]);
  await page.close();
});

test("the language link opens the same page in the other language, and links stay in that language", async ({ page }) => {
  await page.goto(SITE + "/pricing");
  await page.getByRole("link", { name: "Français" }).click();
  await expect(page).toHaveURL(/\/fr\/pricing$/);
  await expect(page.locator("html")).toHaveAttribute("lang", "fr");
  await expect(page).toHaveTitle("Tarifs | OpenProxyAI");

  await page.locator("header").getByRole("link", { name: "Sécurité" }).click();
  await expect(page).toHaveURL(/\/fr\/security$/);
  await page.getByRole("link", { name: "English" }).click();
  await expect(page).toHaveURL(/5199\/security$/);
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Built to be checked");
});

test("on a desktop the full navigation shows and the menu button does not", async ({ browser }) => {
  const page = await (await browser.newContext({ viewport: { width: 1280, height: 800 } })).newPage();
  await page.goto(SITE + "/");
  await expect(page.locator("header").getByRole("link", { name: "Pricing" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Open menu" })).toBeHidden();
});

// The sticky heading column used to wrap above the articles (below ~1040px) while staying sticky (down to 900px),
// so the articles scrolled underneath it and the two texts printed over each other.
for (const width of [901, 980, 1040, 1280]) {
  test(`the sticky column on the home page never covers the articles at ${width}px`, async ({ browser }) => {
    const page = await (await browser.newContext({ viewport: { width, height: 800 } })).newPage();
    await page.goto(SITE + "/");
    await page.locator("#controls article").last().scrollIntoViewIfNeeded();
    const overlap = await page.locator("#controls .story-left").evaluate((left) => {
      const a = left.getBoundingClientRect();
      const b = (left.nextElementSibling as HTMLElement).getBoundingClientRect();
      return Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 1;
    });
    expect(overlap).toBe(false);
  });
}

test.describe("the home page request sample, without motion", () => {
  test.use({ contextOptions: { reducedMotion: "reduce" }, viewport: { width: 1280, height: 800 } });

  test("records a verdict as text, sends nothing and never echoes the match", async ({ page }) => {
    await page.goto(SITE + "/");
    const record = page.getByTestId("audit-record");
    const input = page.getByRole("textbox", { name: "Type a request" });
    // Nothing is sent on its own when the visitor asked for less motion.
    await page.waitForTimeout(2500);
    await expect(record).toContainText("send a request to write the first line");
    // Without a name, a submit before the page is interactive cannot put the text in the URL.
    await expect(input).not.toHaveAttribute("name", /.*/);

    await input.fill("   ");
    await input.press("Enter");
    await expect(record).toContainText("send a request to write the first line");

    const requests: string[] = [];
    page.on("request", (r) => requests.push(`${r.method()} ${r.url()}`));
    await input.fill("mail jane@example.com now");
    await input.press("Enter");
    await expect(record).toContainText("Stopped");
    await expect(record).toContainText("Sample 0001");
    await expect(record).toContainText("Email address");
    await expect(record).not.toContainText("jane@example.com");
    expect(requests.filter((r) => r.startsWith("POST") || r.includes("jane"))).toEqual([]);

    await input.fill("<img src=x onerror=alert(1)>");
    await input.press("Enter");
    await expect(record).toContainText("<img src=x onerror=alert(1)>");
    await expect(record.locator("img")).toHaveCount(0);
    await expect(record).toContainText("Allowed");
    await expect(record).toContainText("Sample 0002");
  });
});

test.describe("the home page request sample, in motion", () => {
  test.use({ viewport: { width: 1280, height: 800 } });

  test("only the last request wins, and a resize mid-flight leaves nothing stuck", async ({ page }) => {
    const errors: string[] = [];
    page.on("pageerror", (e) => errors.push(e.message));
    await page.goto(SITE + "/");
    const record = page.getByTestId("audit-record");
    const tab = (name: string) => page.getByRole("button", { name, exact: true });
    await expect(page.locator("[data-flow-dot]").first()).toBeAttached();

    await tab("Customer SSN").click();
    await page.waitForTimeout(300);
    await tab("Rewrite").click(); // mid-animation
    await expect(record).toContainText("Allowed");
    await page.waitForTimeout(3000);
    await expect(record).not.toContainText("Stopped");
    await expect(page.locator("[data-flow-packet]")).toHaveCSS("opacity", "0");
    await expect(page.locator("[data-flow-tile]").first()).toHaveCSS("fill", "rgb(28, 27, 24)");

    await tab("Card number").click();
    await page.setViewportSize({ width: 375, height: 812 });
    await expect(record).toContainText("Stopped");
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375);
    expect(errors).toEqual([]);
  });

  test("runs one sample by itself when the visitor does nothing", async ({ page }) => {
    await page.goto(SITE + "/");
    await expect(page.getByTestId("audit-record")).toContainText("Sample 0001", { timeout: 10_000 });
  });
});

for (const width of [320, 375]) {
  test(`at ${width}px the diagram chips stay on one line and clear of the gate`, async ({ browser }) => {
    const page = await (await browser.newContext({ viewport: { width, height: 800 }, reducedMotion: "reduce" })).newPage();
    await page.goto(SITE + "/");
    const problems = await page.locator("[data-flow]").evaluate((diagram) => {
      const gate = diagram.querySelector("[data-flow-gate] svg")!.getBoundingClientRect();
      return [...diagram.querySelectorAll<HTMLElement>("[data-node]")].flatMap((chip) => {
        const r = chip.getBoundingClientRect();
        const found: string[] = [];
        if (r.height > 36) found.push(`${chip.dataset.node} wraps`);
        if (Math.min(r.right, gate.right) > Math.max(r.left, gate.left) && Math.min(r.bottom, gate.bottom) > Math.max(r.top, gate.top)) found.push(`${chip.dataset.node} covers the gate`);
        return found;
      });
    });
    expect(problems).toEqual([]);
  });
}

for (const [width, height] of [[1280, 800], [1366, 768], [1920, 1080]]) {
  test(`the request box and its record are on the first screen at ${width}x${height}`, async ({ browser }) => {
    const page = await (await browser.newContext({ viewport: { width, height }, reducedMotion: "reduce" })).newPage();
    await page.goto(SITE + "/");
    await page.waitForTimeout(2000); // the hero rises into place
    await page.getByRole("button", { name: "Customer SSN", exact: true }).evaluate((el: HTMLElement) => el.click());
    const bottom = await page.getByTestId("audit-record").evaluate((el) => el.getBoundingClientRect().bottom + window.scrollY);
    expect(bottom).toBeLessThanOrEqual(height);
  });
}
