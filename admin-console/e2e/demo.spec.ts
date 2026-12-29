import { expect, test } from "@playwright/test";

/** The public demo, with no gateway behind it: any request that leaves the page fails the test. */
test("the demo opens the console with sample data and asks nothing from a gateway", async ({ page }) => {
  const outside: string[] = [];
  page.on("request", (request) => {
    if (/\/(api|v1)\//.test(new URL(request.url()).pathname)) outside.push(request.url());
  });

  await page.goto("/demo");
  await expect(page.getByRole("heading", { name: "Gateway dashboard" })).toBeVisible();
  await expect(page.getByText("A made-up company")).toBeVisible();

  await page.getByRole("link", { name: "Request logs", exact: true }).click();
  await expect(page.getByRole("cell", { name: "Success" }).first()).toBeVisible();

  await page.getByRole("button", { name: "Leave the demo" }).click();
  await expect(page.getByRole("link", { name: "Try the demo" })).toBeVisible();
  expect(outside).toEqual([]);
});
