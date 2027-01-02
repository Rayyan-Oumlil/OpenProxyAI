import { describe, expect, it } from "vitest";

import { pageOnly } from "./webAnalytics";

const sent = (path: string): string => pageOnly({ type: "pageview", url: `https://admin.example.com${path}` }).url;

describe("pageOnly", () => {
  it.each([
    ["/accept-invite?token=secret", "/accept-invite"],
    ["/sso-callback?code=secret", "/sso-callback"],
    ["/logs?user=ana%40example.com#row-4", "/logs"],
  ])("drops the query and the hash: %s", (path, expected) => {
    expect(sent(path)).toBe(`https://admin.example.com${expected}`);
  });

  it.each([
    ["/logs/8f14e45f", "/logs/[id]"],
    ["/rules/42/", "/rules/[id]"],
    ["/conversations/a/b", "/conversations/[id]"],
  ])("replaces what follows the screen's name: %s", (path, expected) => {
    expect(sent(path)).toBe(`https://admin.example.com${expected}`);
  });

  it.each(["/", "/budgets", "/p/aidr"])("keeps a plain screen: %s", (path) => {
    expect(sent(path)).toBe(`https://admin.example.com${path}`);
  });
});
