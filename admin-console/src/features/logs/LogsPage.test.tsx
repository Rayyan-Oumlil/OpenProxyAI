import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Page, RequestLogItem } from "../../api/types";
import { LogsPage } from "./LogsPage";

vi.mock("../../state/AuthContext", () => ({ useAuth: () => ({ token: "tok", user: { role: "admin" } }) }));
vi.mock("../../api/client", () => ({ apiClient: { get: vi.fn() }, API_BASE_URL: "http://api.test" }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn(), warning: vi.fn() } }));
vi.mock("./LogDetailDrawer", () => ({ LogDetailDrawer: ({ logId }: { logId: string | null }) => (logId ? <div role="dialog">drawer for {logId}</div> : null) }));

import { apiClient } from "../../api/client";

const get = vi.mocked(apiClient.get);

function row(overrides: Partial<RequestLogItem> = {}): RequestLogItem {
  return {
    id: "l1",
    created_at: "2026-11-03T10:00:00Z",
    model: "openai/gpt-4o-mini",
    provider: "openai",
    status: "success",
    prompt_tokens: 10,
    completion_tokens: 5,
    total_tokens: 15,
    cost_usd: 0.00001,
    latency_ms: 120,
    ttft_ms: null,
    error_message: null,
    policy_action: "allow",
    policy_reason: null,
    ...overrides,
  };
}

function pageOf(items: RequestLogItem[], extra: Partial<Page<RequestLogItem>> = {}): Page<RequestLogItem> {
  return { items, total: items.length, page: 1, page_size: 20, total_pages: 1, ...extra };
}

function mockApi(logs: (path: string) => Page<RequestLogItem>) {
  get.mockImplementation(async (path: string) => {
    if (path.startsWith("/api/v1/analytics/logs")) return logs(path);
    if (path.startsWith("/api/v1/analytics/policy")) return { total_policy_events: 7, by_action: [{ action: "block", count: 3 }] };
    if (path === "/api/v1/users/u1") return { id: "u1", email: "ada@example.com" };
    if (path === "/api/v1/teams") return [{ id: "t1", name: "Platform" }];
    throw new Error(`unmocked ${path}`);
  });
}

function renderPage(url = "/logs") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[url]}>
        <LogsPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const logCalls = () => get.mock.calls.map((c) => String(c[0])).filter((p) => p.startsWith("/api/v1/analytics/logs"));

beforeEach(() => {
  get.mockReset();
});
afterEach(cleanup);

describe("LogsPage", () => {
  it("calls a reply the caller cancelled cancelled, not an error", async () => {
    mockApi(() => pageOf([row({ status: "cancelled", status_code: 499 })]));
    renderPage();
    expect((await screen.findByText("Cancelled")).closest("[data-verdict]")?.getAttribute("data-verdict")).toBe("neutral");
    expect(screen.queryByText("Error", { selector: "[data-verdict]" })).toBeNull();
  });

  it("opens filtered to one user from the URL, says whose requests these are, and can clear it", async () => {
    mockApi(() => pageOf([row()]));
    renderPage("/logs?user_id=u1&start_date=2026-10-12&status=error");
    expect(await screen.findByText(/Showing requests from ada@example.com/)).toBeTruthy();
    expect(screen.queryByText(/Policy events/)).toBeNull(); // that count is for everyone
    expect(logCalls()[0]).toBe("/api/v1/analytics/logs?page=1&page_size=20&status=error&start_date=2026-10-12&user_id=u1");
    fireEvent.click(screen.getByRole("button", { name: "Show everyone" }));
    await waitFor(() => expect(logCalls().at(-1)).not.toContain("user_id"));
    expect(screen.queryByText(/Showing requests from/)).toBeNull();
  });

  it.each([
    ["passed", "status=success&policy_action=allow"],
    ["flagged", "policy_action=log_only"],
    ["stopped", "policy_action=block"],
    ["failed", "status=error&policy_action=allow"],
  ])("opens on the %s requests when the link asks for them", async (result, query) => {
    mockApi(() => pageOf([row()]));
    renderPage(`/logs?result=${result}`);
    await waitFor(() => expect(get.mock.calls.some(([path]) => path === `/api/v1/analytics/logs?page=1&page_size=20&${query}`)).toBe(true));
  });

  it("shows the period's totals, with the failures one click away", async () => {
    mockApi(() => pageOf([row()]));
    const answer = get.getMockImplementation()!;
    get.mockImplementation(async (path: string, token: string) =>
      path.startsWith("/api/v1/analytics/overview")
        ? { overview: { total_requests: 1019, failed_requests: 63, policy_blocked_requests: 32, avg_latency_ms: 860, p95_latency_ms: 3000 } }
        : answer(path, token),
    );
    renderPage();
    const figures = await screen.findByRole("region", { name: "Key figures" });
    expect(within(figures).getByText("1,019")).not.toBeNull();
    expect(within(figures).getByRole("link", { name: "31" }).getAttribute("href")).toBe("/logs?result=failed");
  });

  it("lists requests with status, policy verdict, tokens, latency and cost", async () => {
    mockApi(() => pageOf([row(), row({ id: "l2", status: "error", policy_action: "block", policy_reason: "blocked_keyword", total_tokens: 0, latency_ms: 4, cost_usd: 0 })]));
    renderPage();
    await screen.findByText("blocked_keyword");
    const table = screen.getByRole("table", { name: "Request logs" }); // the filter menus also contain "Success" and "Error"
    expect(within(table).getByText("Success")).toBeTruthy();
    expect(within(table).getByText("Error")).toBeTruthy();
    expect(within(table).getByText("Blocked")).toBeTruthy();
    expect(screen.getByText("Policy events (30d): 7")).toBeTruthy();
  });

  it("opens the detail drawer for the clicked request", async () => {
    mockApi(() => pageOf([row()]));
    renderPage();
    fireEvent.click(await screen.findByText("openai/gpt-4o-mini"));
    expect(await screen.findByText("drawer for l1")).toBeTruthy();
  });

  it("sends the chosen filters to the API and returns to page 1", async () => {
    mockApi(() => pageOf([row()], { page: 2, total: 40, total_pages: 2 }));
    renderPage();
    await screen.findByText("openai/gpt-4o-mini");
    fireEvent.change(screen.getByLabelText("Status"), { target: { value: "error" } });
    fireEvent.change(screen.getByLabelText("Policy Reason"), { target: { value: "blocked_keyword" } });
    await waitFor(() => {
      const last = logCalls().at(-1)!;
      expect(last).toContain("status=error");
      expect(last).toContain("policy_reason=blocked_keyword");
      expect(last).toContain("page=1");
    });
  });

  it("keeps the filters on screen when they match nothing, so they can be cleared", async () => {
    mockApi((path) => (path.includes("status=error") ? pageOf([]) : pageOf([row()])));
    renderPage();
    await screen.findByText("openai/gpt-4o-mini");
    fireEvent.change(screen.getByLabelText("Status"), { target: { value: "error" } });

    expect(await screen.findByText("No requests match these filters")).toBeTruthy();
    const status = screen.getByLabelText("Status") as HTMLSelectElement; // still there
    fireEvent.change(status, { target: { value: "all" } });
    expect(await screen.findByText("openai/gpt-4o-mini")).toBeTruthy();
  });

  it("pages forward and back, with the buttons disabled at the ends", async () => {
    mockApi((path) => (path.includes("page=2") ? pageOf([row({ id: "l2", model: "second-page-model" })], { page: 2, total: 40, total_pages: 2 }) : pageOf([row()], { page: 1, total: 40, total_pages: 2 })));
    renderPage();
    await screen.findByText("openai/gpt-4o-mini");
    expect((screen.getByRole("button", { name: "Previous page" }) as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: "Next page" }));
    expect(await screen.findByText("second-page-model")).toBeTruthy();
    expect((screen.getByRole("button", { name: "Next page" }) as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByText(/Page 2 of 2/)).toBeTruthy();
  });

  it("shows the empty state when there are no logs at all", async () => {
    mockApi(() => pageOf([]));
    renderPage();
    expect(await screen.findByText("No request logs")).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Request logs" })).toBeTruthy();
  });

  it("keeps the page and filters when loading fails, with a retry", async () => {
    get.mockRejectedValue(new Error("boom"));
    renderPage();
    expect(await screen.findByText("Unable to load logs")).toBeTruthy();
    expect(screen.getByLabelText("Status")).toBeTruthy();
    expect(screen.getByText("Try again")).toBeTruthy();
  });
});

describe("LogsPage search and latency", () => {
  it("searches on the gateway and says how slow the matches were", async () => {
    mockApi(() => pageOf([row()], { avg_latency_ms: 120, p95_latency_ms: 900 } as never));
    renderPage();
    expect(await screen.findByText(/95 in 100 within 900/)).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Search"), { target: { value: "timeout" } });
    await waitFor(() => expect(logCalls().some((path) => path.includes("q=timeout"))).toBe(true));
  });
});

describe("LogsPage people", () => {
  it("says who sent each request, when the gateway says", async () => {
    mockApi(() => pageOf([row({ user_email: "ada@example.com" } as never)]));
    renderPage();
    expect(await screen.findByRole("cell", { name: "ada@example.com" })).toBeTruthy();
  });
});
