import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes, useNavigate } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AdminLayout } from "./AdminLayout";
import { ThemeProvider } from "../../state/ThemeContext";
import { PRODUCTS } from "./nav";

const HOME_PAGES = PRODUCTS[0].groups.flatMap((g) => g.items);

const policy = vi.hoisted(() => vi.fn());
vi.mock("../../api/client", () => ({ apiClient: { get: policy } }));

vi.mock("../../state/AuthContext", () => ({
  useAuth: () => ({
    token: "t",
    user: { name: "Ada Admin", email: "ada@example.com", role: "admin" },
    logout: vi.fn(),
  }),
}));

function setViewport(desktop: boolean) {
  window.matchMedia = ((query: string) => ({
    matches: desktop && query.includes("min-width: 1024px"),
    media: query,
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
    addListener: () => undefined,
    removeListener: () => undefined,
    dispatchEvent: () => false,
    onchange: null,
  })) as unknown as typeof window.matchMedia;
}

function GoToLogs() {
  const navigate = useNavigate();
  return (
    <button type="button" onClick={() => navigate("/logs")}>
      go to logs
    </button>
  );
}

function renderLayout(path = "/") {
  return render(
    <QueryClientProvider client={new QueryClient()}>
    <ThemeProvider>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/" element={<AdminLayout />}>
            <Route index element={<h1>Dashboard page</h1>} />
            <Route path="logs" element={<h1>Logs page</h1>} />
            <Route path="logs/:id" element={<h1>Trace page</h1>} />
            <Route path="audit" element={<h1>Audit page</h1>} />
            <Route path="api-keys" element={<h1>Keys page</h1>} />
          </Route>
        </Routes>
        <GoToLogs />
      </MemoryRouter>
    </ThemeProvider>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  window.localStorage.clear();
  policy.mockReset().mockResolvedValue({ enforcement_mode: "enforce" });
});

afterEach(cleanup);

describe("AdminLayout on a wide screen", () => {
  beforeEach(() => setViewport(true));

  it("lists every gateway page under its section, with nothing folded away", () => {
    renderLayout("/api-keys");
    const nav = screen.getByRole("navigation", { name: "Main" });
    expect(within(nav).getAllByRole("link").map((a) => a.textContent)).toEqual([
      "Users and roles", "Teams", "API keys", "Policy", "Policy as code", "Policy plugins",
      "Provider keys", "Model registry", "Provider health", "MCP servers", "Connectors", "Routing and caching",
      "Channels", "Playground", "Company chat", "Assistant chat", "Batch jobs",
    ]);
    for (const name of ["Access and rules", "Models and tools", "Use"])
      expect(within(nav).getByRole("heading", { name })).not.toBeNull();
    expect(screen.queryByRole("button", { name: "Open navigation" })).toBeNull();
  });

  it("has a first menu with one entry per module, marking the one you are in", () => {
    renderLayout("/audit");
    const modules = screen.getByRole("navigation", { name: "Modules" });
    expect(within(modules).getAllByRole("link").map((a) => a.textContent)).toEqual([
      "Home", "Gateway", "Governance", "DLP", "Observe", "Intel", "Foundry", "Assure", "Detect", "Factory", "Settings",
    ]);
    expect(within(modules).getByRole("link", { name: "Settings" }).getAttribute("aria-current")).toBe("true");
  });

  it.each([
    ["enforce", "Enforcing policy"],
    ["log_only", "Recording only"],
    ["off", "Policy off"],
  ])("says in the top bar what the policy does when it is %s", async (mode, label) => {
    policy.mockResolvedValue({ enforcement_mode: mode });
    renderLayout();
    expect(await screen.findByText(label)).not.toBeNull();
    expect(policy).toHaveBeenCalledWith("/api/v1/organizations/current/policy", "t");
  });

  it("says nothing about the policy when it cannot be read", async () => {
    policy.mockRejectedValue(new Error("403"));
    renderLayout();
    await waitFor(() => expect(policy).toHaveBeenCalled());
    expect(screen.queryByText(/Enforcing policy|Recording only|Policy off/)).toBeNull();
  });

  it("keeps every page reachable from the icon rail, which has no section buttons", () => {
    renderLayout();
    fireEvent.click(screen.getByRole("button", { name: "Collapse sidebar" }));
    expect(within(screen.getByRole("navigation", { name: "Main" })).getAllByRole("link").length).toBe(
      HOME_PAGES.length,
    );
  });

  it("marks the current page for assistive tech", () => {
    renderLayout("/audit");
    expect(
      screen
        .getByRole("link", { name: "Audit log" })
        .getAttribute("aria-current"),
    ).toBe("page");
    expect(
      screen
        .getByRole("link", { name: "Organization" })
        .hasAttribute("aria-current"),
    ).toBe(false);
  });

  it("offers a skip link to the main landmark", () => {
    renderLayout();
    expect(
      screen
        .getByRole("link", { name: "Skip to content" })
        .getAttribute("href"),
    ).toBe("#main-content");
    expect(screen.getByRole("main").id).toBe("main-content");
  });

  it("collapses to icons with the button and with Ctrl+B, keeping accessible names", () => {
    const { container } = renderLayout();
    const shell = container.querySelector(".shell")!;
    expect(shell.getAttribute("data-collapsed")).toBe("false");
    fireEvent.click(screen.getByRole("button", { name: "Collapse sidebar" }));
    expect(shell.getAttribute("data-collapsed")).toBe("true");
    expect(screen.getByRole("link", { name: "Get started" })).not.toBeNull(); // label is sr-only, not removed
    fireEvent.keyDown(window, { key: "b", ctrlKey: true });
    expect(shell.getAttribute("data-collapsed")).toBe("false");
    expect(window.localStorage.getItem("sidebarCollapsed")).toBe("false");
  });

  it("shows who is signed in", () => {
    renderLayout();
    expect(screen.getByText("Ada Admin")).not.toBeNull();
    expect(screen.getByText("admin")).not.toBeNull();
    expect(screen.getByRole("button", { name: "Sign out" })).not.toBeNull();
  });
});

describe("AdminLayout below 1024px", () => {
  beforeEach(() => setViewport(false));

  it("hides the rail behind a menu button", () => {
    renderLayout();
    expect(screen.queryByRole("navigation", { name: "Main" })).toBeNull();
    const button = screen.getByRole("button", { name: "Open navigation" });
    expect(button.getAttribute("aria-expanded")).toBe("false");
    expect(button.getAttribute("aria-controls")).toBe("nav-drawer");
  });

  it("opens a modal drawer with the full navigation", () => {
    renderLayout();
    fireEvent.click(screen.getByRole("button", { name: "Open navigation" }));
    const drawer = screen.getByRole("dialog", { name: "Navigation" });
    expect(drawer.id).toBe("nav-drawer");
    expect(within(drawer).getAllByRole("link").length).toBe(
      PRODUCTS.length + HOME_PAGES.length,
    );
    expect(
      within(drawer).getByRole("button", { name: "Close navigation" }),
    ).not.toBeNull();
  });

  it("closes with Escape", () => {
    renderLayout();
    fireEvent.click(screen.getByRole("button", { name: "Open navigation" }));
    fireEvent.keyDown(screen.getByRole("dialog"), { key: "Escape" });
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("returns focus to the menu button when the drawer closes", async () => {
    renderLayout();
    const menu = screen.getByRole("button", { name: "Open navigation" });
    fireEvent.click(menu);
    fireEvent.keyDown(screen.getByRole("dialog"), { key: "Escape" });
    await waitFor(() => expect(document.activeElement).toBe(menu));
  });

  it("closes with the close button", () => {
    renderLayout();
    fireEvent.click(screen.getByRole("button", { name: "Open navigation" }));
    fireEvent.click(screen.getByRole("button", { name: "Close navigation" }));
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("closes itself after you pick a page", () => {
    renderLayout();
    fireEvent.click(screen.getByRole("button", { name: "Open navigation" }));
    fireEvent.click(
      within(screen.getByRole("dialog")).getByRole("link", {
        name: "Observe",
      }),
    );
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(screen.getByRole("heading", { name: "Logs page" })).not.toBeNull();
  });

  it("closes when the route changes some other way", () => {
    renderLayout();
    fireEvent.click(screen.getByRole("button", { name: "Open navigation" }));
    expect(screen.getByRole("dialog")).not.toBeNull();
    fireEvent.click(
      screen.getByRole("button", { name: "go to logs", hidden: true }),
    );
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("ignores the Ctrl+B shortcut, which only makes sense for the pinned rail", () => {
    const { container } = renderLayout();
    fireEvent.keyDown(window, { key: "b", ctrlKey: true });
    expect(
      container.querySelector(".shell")!.getAttribute("data-collapsed"),
    ).toBe("false");
  });
});

describe("AdminLayout page bar", () => {
  beforeEach(() => setViewport(true));

  it("shows a trail only on pages the sidebar does not list", () => {
    renderLayout("/audit");
    expect(screen.queryByRole("navigation", { name: "Breadcrumb" })).toBeNull();
    cleanup();

    renderLayout("/logs/abc");
    const crumbs = screen.getByRole("navigation", { name: "Breadcrumb" });
    expect(within(crumbs).getByRole("link", { name: "Request logs" })).not.toBeNull();
    expect(
      within(crumbs).getByText("Request trace").getAttribute("aria-current"),
    ).toBe("page");
  });

  it("opens the command palette from the Search button and with Ctrl+K, and Ctrl+K again closes it", async () => {
    renderLayout();
    expect(
      screen.queryByRole("dialog", { name: "Command palette" }),
    ).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: /^Search/ }));
    expect(
      await screen.findByRole("dialog", { name: "Command palette" }),
    ).not.toBeNull();
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    await waitFor(() =>
      expect(
        screen.queryByRole("dialog", { name: "Command palette" }),
      ).toBeNull(),
    );

    fireEvent.keyDown(window, { key: "k", metaKey: true });
    expect(
      await screen.findByRole("dialog", { name: "Command palette" }),
    ).not.toBeNull();
  });

  it("goes to the chosen page from the palette", async () => {
    renderLayout();
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    const box = await screen.findByRole("combobox", {
      name: "Go to page or action",
    });
    fireEvent.change(box, { target: { value: "request logs" } });
    fireEvent.keyDown(box, { key: "Enter" });
    expect(
      await screen.findByRole("heading", { name: "Logs page" }),
    ).not.toBeNull();
  });
});
