import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import type { ReactElement } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { apiClient } from "./api/client";
import { LoginPage } from "./features/auth/LoginPage";
import { ReportsPage } from "./features/detection/ReportsPage";
import { DlpOverview } from "./features/dlp/DlpOverview";
import { FoundryOverview } from "./features/foundry/FoundryOverview";
import { ChannelsPage } from "./features/gateway/ChannelsPage";
import { InventoryPage } from "./features/governance/InventoryPage";
import { IntelligenceOverview } from "./features/intelligence/IntelligenceOverview";
import { navigationCommands } from "./features/layout/commands";
import { visibleProducts } from "./features/layout/nav";
import { SCREEN_PATHS } from "./features/screens/paths";

vi.mock("./state/AuthContext", () => ({ useAuth: () => ({ token: "t", user: { role: "admin" }, login: vi.fn(), isAuthenticating: false, error: null }) }));

/** Every file allowed to read made-up data. A new one needs a `showSamples()` guard and a case below. */
const SAMPLE_READERS = [
  "features/auth/LoginPage.tsx",
  "features/detection/ReportsPage.tsx",
  "features/dlp/DlpOverview.tsx",
  "features/dlp/TopPeople.tsx",
  "features/dlp/useIncidentReviews.ts",
  "features/foundry/FoundryOverview.tsx",
  "features/gateway/ChannelsPage.tsx",
  "features/governance/InventoryPage.tsx",
  "features/governance/inventory.ts",
  "features/intelligence/IntelligenceOverview.tsx",
  "features/intelligence/TopicsPanel.tsx",
  "features/screens/define.ts",
  "features/screens/views/assurance.ts",
  "features/screens/views/detection.ts",
  "features/screens/views/dlp.ts",
  "features/screens/views/factory.ts",
  "features/screens/views/governance.ts",
  "features/screens/views/intelligence.ts",
  "features/screens/views/observability.ts",
];

function files(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    return statSync(path).isDirectory() ? files(path) : [path];
  });
}

const PAGES: [string, ReactElement, RegExp][] = [
  ["login", <LoginPage />, /How requests are decided/],
  ["weekly report", <ReportsPage />, /In one line|Send to the board list/],
  ["DLP overview", <DlpOverview />, /Masked before sending/],
  ["knowledge foundry", <FoundryOverview />, /Silver|Generate synthetic data|Approvals/],
  ["channels", <ChannelsPage />, /Browser extension|VS Code extension/],
  ["inventory", <InventoryPage />, /Agents|Data connectors|agents/i],
  ["conversation intelligence", <IntelligenceOverview />, /Judge score|What people ask about|Answers to review/],
];

beforeEach(() => {
  vi.stubEnv("DEV", false);
  vi.spyOn(apiClient, "get").mockRejectedValue(new Error("offline"));
});

afterEach(() => {
  cleanup();
  vi.unstubAllEnvs();
  vi.restoreAllMocks();
  window.sessionStorage.clear();
});

describe("a_production_build_shows_no_sample_data", () => {
  it("knows every file that reads sample data", () => {
    const src = __dirname;
    const readers = files(src)
      .filter((path) => /\.tsx?$/.test(path) && !/\.test\./.test(path))
      .filter((path) => !relative(src, path).startsWith("sample-data") && /from "[./]*sample-data\//.test(readFileSync(path, "utf8")))
      .map((path) => relative(src, path).replaceAll("\\", "/"));
    expect(readers.sort()).toEqual([...SAMPLE_READERS].sort());
  });

  it("has no menu entry for a sample screen", () => {
    const shown = navigationCommands().map((command) => command.to!.slice(1));
    expect(shown.filter((path) => (SCREEN_PATHS as readonly string[]).includes(path))).toEqual([]);
    expect(visibleProducts().map((p) => p.key)).not.toContain("ai_factory");
    expect(visibleProducts().find((p) => p.key === "aidr")?.home).toBe("/reports");
  });

  it("keeps them in the demo", () => {
    window.sessionStorage.setItem("openproxy_demo", "1");
    expect(visibleProducts().map((p) => p.key)).toContain("ai_factory");
  });

  it.each(PAGES)("shows none on the %s page", async (_, page, sample) => {
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <MemoryRouter>{page}</MemoryRouter>
      </QueryClientProvider>,
    );
    await screen.findAllByRole("heading");
    expect(document.body.textContent).not.toMatch(sample);
  });
});
