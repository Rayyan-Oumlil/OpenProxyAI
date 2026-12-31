import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { apiClient } from "../../api/client";
import { ThemeProvider } from "../../state/ThemeContext";
import { AdminLayout } from "../layout/AdminLayout";
import { navigationCommands } from "../layout/commands";
import { moduleForPath, PRODUCTS, productForPath } from "../layout/nav";

vi.mock("../../state/AuthContext", () => ({
  useAuth: () => ({ token: "t", user: { name: "Ada", email: "ada@example.com", role: "admin" }, logout: vi.fn() }),
}));

function renderAt(path: string) {
  return render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ThemeProvider>
        <MemoryRouter initialEntries={[path]}>
          <Routes>
            <Route path="/" element={<AdminLayout />}>
              <Route path="datasets" element={<h1>Datasets page</h1>} />
              <Route path="logs" element={<h1>Logs page</h1>} />
            </Route>
          </Routes>
        </MemoryRouter>
      </ThemeProvider>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  window.localStorage.clear();
  window.matchMedia = ((query: string) => ({
    matches: query.includes("min-width: 1024px"),
    media: query,
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
  })) as unknown as typeof window.matchMedia;
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("products", () => {
  it("lists Home and the gateway, the eight modules, then Settings", () => {
    expect(PRODUCTS.map((p) => p.key)).toEqual([
      "home",
      "gateway",
      "governance",
      "dlp",
      "observability",
      "conversation_intelligence",
      "knowledge_foundry",
      "assurance",
      "aidr",
      "ai_factory",
      "settings",
    ]);
  });

  it("finds the product that owns a path, and falls back to Home", () => {
    expect(productForPath("/datasets").key).toBe("knowledge_foundry");
    expect(productForPath("/p/dlp").key).toBe("dlp");
    expect(productForPath("/logs/abc").key).toBe("observability");
    expect(productForPath("/nonsense").key).toBe("home");
  });

  it("gates a page by its own module when it is listed under another", () => {
    expect(moduleForPath("/policy-plugins").key).toBe("dlp");
    expect(moduleForPath("/logs").key).toBe("gateway");
  });

  it("leaves out of the command palette the pages of a module the org does not have", () => {
    const routes = navigationCommands((key) => key !== "knowledge_foundry").map((c) => c.to);
    expect(routes).not.toContain("/datasets");
    expect(routes).toContain("/api-keys");
  });

  it("shows only the current module's pages in the sidebar, and marks locked modules in the rail", async () => {
    vi.spyOn(apiClient, "get").mockResolvedValue({ modules: ["knowledge_foundry"] });
    renderAt("/datasets");
    const nav = screen.getByRole("navigation", { name: "Main" });
    expect(within(nav).getByRole("link", { name: "Pipeline" })).not.toBeNull();
    expect(within(nav).queryByRole("link", { name: "API keys" })).toBeNull();
    const modules = screen.getByRole("navigation", { name: "Modules" });
    expect(await within(modules).findByRole("link", { name: /^DLP\s*\(locked\)$/ })).not.toBeNull();
    expect(within(modules).getByRole("link", { name: "Gateway" })).not.toBeNull();
  });

  it("never locks the request logs, which are not part of any module", async () => {
    const get = vi.spyOn(apiClient, "get").mockResolvedValue({ modules: [] });
    renderAt("/logs");
    await vi.waitFor(() => expect(get).toHaveBeenCalled());
    expect(await screen.findByRole("heading", { name: "Logs page" })).not.toBeNull();
  });

  it("shows a locked message instead of a page the org does not have", async () => {
    vi.spyOn(apiClient, "get").mockResolvedValue({ modules: ["governance"] });
    renderAt("/datasets");
    expect(await screen.findByRole("heading", { name: "Knowledge Foundry is not in your plan" })).not.toBeNull();
    expect(screen.queryByRole("heading", { name: "Datasets page" })).toBeNull();
  });

  it("shows every page when the API does not say which modules exist", async () => {
    const get = vi.spyOn(apiClient, "get").mockResolvedValue({});
    renderAt("/datasets");
    await vi.waitFor(() => expect(get).toHaveBeenCalled());
    expect(screen.getByRole("heading", { name: "Datasets page" })).not.toBeNull();
    expect(screen.queryByRole("link", { name: /locked/ })).toBeNull();
  });
});
