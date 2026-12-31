import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { AnalyticsResponse } from "../../api/types";
import { DashboardPage } from "./DashboardPage";
import { shiftDay } from "./metrics";

const auth = vi.hoisted(() => ({ role: "admin" }));
vi.mock("../../state/AuthContext", () => ({ useAuth: () => ({ token: "tok", user: { role: auth.role } }) }));
vi.mock("../../api/client", () => ({ apiClient: { get: vi.fn(), getBlob: vi.fn() } }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));
vi.mock("../../components/charts/DailyTrendChart", () => ({
  DailyTrendChart: ({ data, label }: { data: unknown[]; label: string }) => <div>{`${label}: ${data.length} days`}</div>,
}));
vi.mock("../../components/charts/TopModelsChart", () => ({
  TopModelsChart: ({ data }: { data: { model: string }[] }) => <div>{`models: ${data.map((m) => m.model).join()}`}</div>,
}));

import { apiClient } from "../../api/client";

const get = vi.mocked(apiClient.get);

const END = "2026-11-10";

function days(count: number, perDay: { requests: number; cost: number }, endIso = END) {
  return Array.from({ length: count }, (_, i) => ({
    date: shiftDay(endIso, i - (count - 1)),
    requests: perDay.requests,
    tokens: perDay.requests * 15,
    cost_usd: perDay.cost,
    avg_latency_ms: 100,
  }));
}

function overview(trend: ReturnType<typeof days>, overrides: Partial<AnalyticsResponse["overview"]> = {}): AnalyticsResponse {
  return {
    overview: {
      period_days: 30,
      total_requests: 600,
      successful_requests: 590,
      failed_requests: 10,
      policy_blocked_requests: 4,
      policy_flagged_requests: 2,
      total_tokens: 9000,
      total_cost_usd: 60,
      avg_latency_ms: 100,
      avg_ttft_ms: 40,
      p50_latency_ms: 90,
      p95_latency_ms: 300,
      p99_latency_ms: 400,
      projected_month_end_cost_usd: 180,
      forecast_basis_days: 10,
      ...overrides,
    },
    by_model: [{ model: "openai/gpt-4o-mini", provider: "openai", requests: 600, tokens: 9000, cost_usd: 60 }],
    by_user: [{ user_id: "u1", email: "ada@example.com", requests: 600, tokens: 9000, cost_usd: 60, blocked: 4, failed: 6, last_request_at: "2026-11-10T09:00:00Z" }],
    by_team: [{ team_id: "t1", name: "Platform", requests: 600, tokens: 9000, cost_usd: 60 }],
    by_key: [
      { api_key_id: "k1", name: "ci-bot", key_prefix: "opai_dev_ab12", requests: 400, tokens: 6000, cost_usd: 45 },
      { api_key_id: "k2", name: null, key_prefix: "opai_dev_cd34", requests: 200, tokens: 3000, cost_usd: 15 },
    ],
    daily_trend: trend,
    generated_at: `${END}T12:00:00+00:00`,
  } as AnalyticsResponse;
}

/** Answers each analytics window by its period_days, the way the backend does. */
function mockApi({ budget = "100" as string | null, failOverview = false, cache = { exact_hits: 1, semantic_hits: 1, misses: 6 } } = {}) {
  get.mockImplementation(async (path: string) => {
    if (path.startsWith("/api/v1/analytics/overview")) {
      if (failOverview) throw new Error("backend down");
      const periodDays = Number(new URL(`http://x${path}`).searchParams.get("period_days"));
      if (periodDays === 60) return overview([...days(30, { requests: 10, cost: 1 }, shiftDay(END, -30)), ...days(30, { requests: 20, cost: 2 })]);
      if (periodDays === 10) return overview(days(10, { requests: 5, cost: 5 }));
      return overview(days(periodDays, { requests: 20, cost: 2 }));
    }
    if (path.startsWith("/api/v1/analytics/cache")) return cache;
    if (path.startsWith("/api/v1/analytics/policy")) {
      return {
        by_reason: [
          { reason_code: "pii_detected", action: "block", count: 2 },
          { reason_code: "blocked_keyword", action: "block", count: 1 },
          { reason_code: "blocked_keyword", action: "log_only", count: 9 },
        ],
      };
    }
    if (path.startsWith("/api/v1/analytics/logs")) {
      return {
        items: [
          { id: "l1", created_at: "2026-11-10T10:00:00Z", model: "openai/gpt-4o-mini", status: "error", status_code: 446, policy_action: "block", policy_reason: "pii_detected", error_message: null },
          { id: "l2", created_at: "2026-11-10T09:00:00Z", model: "github__deploy", status: "error", status_code: 446, policy_action: "allow", policy_reason: null, error_message: "Tool drifted" },
          { id: "l3", created_at: "2026-11-10T08:00:00Z", model: "openai/gpt-4o", status: "error", status_code: 429, policy_action: "allow", policy_reason: null, error_message: "rate_limited:user_budget_daily_usd" },
        ],
      };
    }
    if (path === "/api/v1/organizations/current") return { budget_monthly_usd: budget };
    if (path === "/api/v1/teams") return [{ id: "t1", name: "Platform" }];
    throw new Error(`unmocked ${path}`);
  });
}

function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <DashboardPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  get.mockReset();
  auth.role = "admin";
});
afterEach(() => window.localStorage.clear());

afterEach(cleanup);

describe("DashboardPage", () => {
  it("shows each KPI with its change against the previous period", async () => {
    mockApi();
    renderPage();
    const kpis = await screen.findByRole("region", { name: "Key metrics" });
    const requests = within(kpis).getByText("Requests").closest("article") as HTMLElement;
    expect(within(requests).getByText("600")).toBeTruthy();
    // 30 days at 20/day against 30 days at 10/day: up 100%, judged as neutral for volume
    await waitFor(() => expect(requests.textContent).toContain("100.0%"));
    expect(requests.textContent).toContain("vs previous 30 days");
    const cost = within(kpis).getByText("Cost").closest("article") as HTMLElement;
    await waitFor(() => expect(cost.querySelector(".kpi__delta--bad")).not.toBeNull()); // cost doubling is bad news
  });

  it("explains the budget position and warns when the projection exceeds it", async () => {
    mockApi({ budget: "100" });
    renderPage();
    const panel = (await screen.findByText("Budget burn-down this month")).closest("section") as HTMLElement;
    // 10 days at $5 = $50 spent; projected 50 / 10 * 30 = $150 against a $100 budget
    expect(await within(panel).findByText(/Spent \$50\.00 of \$100\.00 budget \(50%\), projected \$150\.00 by month end\. On track to exceed the budget\./)).toBeTruthy();
    expect(within(panel).getByRole("img", { name: /Budget burn-down/ })).toBeTruthy();
  });

  it("tells the admin when no budget is set instead of drawing a made-up one", async () => {
    mockApi({ budget: null });
    renderPage();
    expect(await screen.findByText(/No monthly budget is set/)).toBeTruthy();
  });

  it("does not compare a 90-day window with a previous period the backend cannot return", async () => {
    mockApi();
    renderPage();
    await screen.findByRole("region", { name: "Key metrics" });
    fireEvent.change(screen.getByRole("combobox", { name: "Time period" }), { target: { value: "90" } });
    expect(await screen.findByText("Last 90 days. No previous period to compare.")).toBeTruthy();
    const paths = get.mock.calls.map((c) => String(c[0]));
    expect(paths.some((p) => p.includes("period_days=180"))).toBe(false);
  });

  it("hides the org budget while a team is selected, and says why", async () => {
    mockApi();
    renderPage();
    await screen.findByRole("region", { name: "Key metrics" });
    fireEvent.change(await screen.findByLabelText("Filter by team"), { target: { value: "t1" } });
    expect(await screen.findByText(/applies to the whole organization/)).toBeTruthy();
  });

  it("shows spend by API key or team, one table at a time, to admins only", async () => {
    mockApi();
    renderPage();
    const keys = await screen.findByRole("table", { name: "Cost by API key" });
    expect(within(keys).getByText("ci-bot")).toBeTruthy();
    expect(within(keys).getByText("Unnamed")).toBeTruthy(); // a key with no name still identifies by prefix
    expect(within(keys).getByText("opai_dev_cd34")).toBeTruthy();
    expect(within(keys).getByText("$45.00")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "By user" })).toBeNull(); // users have their own panel
    fireEvent.click(screen.getByRole("button", { name: "By team" }));
    expect(screen.getByRole("table", { name: "Cost by team" })).toBeTruthy();
    cleanup();

    auth.role = "member";
    get.mockClear();
    mockApi();
    renderPage();
    await screen.findByRole("region", { name: "Key metrics" });
    expect(screen.queryByRole("table")).toBeNull();
    expect(get.mock.calls.some((c) => c[0] === "/api/v1/organizations/current")).toBe(false);
  });

  it("shows each user's activity to admins, linking to that user's requests in the same period", async () => {
    mockApi();
    renderPage();
    const table = await screen.findByRole("table", { name: "User activity" });
    const all = within(table).getByRole("link", { name: "ada@example.com" });
    expect(all.getAttribute("href")).toBe("/logs?user_id=u1&start_date=2026-10-12");
    const problems = within(table).getByRole("link", { name: "4 refused: see ada@example.com's refused and failed requests" });
    expect(problems.getAttribute("href")).toBe("/logs?user_id=u1&start_date=2026-10-12&status=error");
    expect(problems.textContent).toBe("4");
    cleanup();

    auth.role = "member";
    mockApi();
    renderPage();
    await screen.findByRole("region", { name: "Key metrics" });
    expect(screen.queryByRole("table", { name: "User activity" })).toBeNull();
  });

  it("says why requests were refused, including refusals with no recorded reason", async () => {
    mockApi();
    renderPage();
    const panel = await screen.findByRole("region", { name: "Why requests were refused" });
    await waitFor(() => expect(panel.textContent).toContain("PII detected"));
    const rows = within(panel).getAllByRole("listitem").map((li) => li.textContent);
    // 4 blocked: 2 PII, 1 keyword, 1 the policy summary has no reason for. Log-only events are not refusals.
    expect(rows).toEqual(["PII detected2", "Blocked keyword1", "No recorded reason1"]);
  });

  it("lists the latest refused and failed requests, each linking to its trace", async () => {
    mockApi();
    renderPage();
    const panel = await screen.findByRole("region", { name: "Latest refused and failed requests" });
    const blocked = await within(panel).findByRole("link", { name: /openai\/gpt-4o-mini/ });
    expect(blocked.getAttribute("href")).toBe("/logs/l1");
    expect(blocked.textContent).toContain("Blocked");
    expect(blocked.textContent).toContain("PII detected");
    // an MCP refusal is a 446 even though the org policy said allow
    const tool = within(panel).getByRole("link", { name: /github__deploy/ });
    expect(tool.textContent).toContain("Blocked");
    expect(tool.textContent).toContain("Tool drifted");
    const failed = within(panel).getByRole("link", { name: /openai\/gpt-4o(?!-)/ });
    expect(failed.textContent).toContain("Error");
    expect(failed.textContent).toContain("Rate limited: user budget daily usd");
    expect(within(panel).getByRole("link", { name: "All request logs" }).getAttribute("href")).toBe("/logs");
  });

  it("does not show org-wide refusals as a team's", async () => {
    mockApi();
    renderPage();
    await screen.findByRole("region", { name: "Key metrics" });
    fireEvent.change(await screen.findByLabelText("Filter by team"), { target: { value: "t1" } });
    await waitFor(() => expect(screen.queryByRole("region", { name: "Why requests were refused" })).toBeNull());
    expect(screen.queryByRole("region", { name: "Latest refused and failed requests" })).toBeNull();
  });

  it("shows the selected period in the shared time range picker", async () => {
    mockApi();
    renderPage();
    await screen.findByRole("region", { name: "Key metrics" });
    const picker = screen.getByRole("combobox", { name: "Time period" }) as HTMLSelectElement;
    expect(picker.value).toBe("30");
  });

  function tile(label: string) {
    const tiles = screen.getByRole("region", { name: "Reliability and governance" });
    return within(tiles).getByText(label).closest("article") as HTMLElement;
  }
  const cacheTile = () => tile("Cache hit rate");

  it("leaves policy blocks out of the success rate and the failure count", async () => {
    mockApi();
    renderPage();
    await screen.findByRole("region", { name: "Key metrics" });
    // 600 requests, 4 blocked on purpose: 590 of the other 596 succeeded
    expect(tile("Success rate").textContent).toContain("99.0%");
    expect(tile("Success rate").textContent).toContain("6 failed, blocks not counted");
  });

  it("describes flagged requests as allowed ones", async () => {
    mockApi();
    renderPage();
    await screen.findByRole("region", { name: "Key metrics" });
    expect(tile("Policy flagged").textContent).toContain("Allowed, logged for review");
  });

  it("draws sparklines only once there are three days of traffic", async () => {
    mockApi();
    renderPage();
    const kpis = await screen.findByRole("region", { name: "Key metrics" });
    await waitFor(() => expect(kpis.querySelectorAll(".kpi__spark").length).toBe(4));
    cleanup();

    get.mockImplementation(async (path: string) => {
      if (path.startsWith("/api/v1/analytics/overview")) return overview(days(2, { requests: 5, cost: 1 }));
      if (path.startsWith("/api/v1/analytics/cache")) return { exact_hits: 0, semantic_hits: 0, misses: 0 };
      if (path === "/api/v1/teams") return [];
      if (path.startsWith("/api/v1/analytics/policy")) return { by_reason: [] };
      if (path.startsWith("/api/v1/analytics/logs")) return { items: [] };
      return { budget_monthly_usd: null };
    });
    renderPage();
    const young = await screen.findByRole("region", { name: "Key metrics" });
    expect(young.querySelectorAll(".kpi__spark").length).toBe(0);
  });

  it("shows the cache hit rate for the selected period", async () => {
    mockApi();
    renderPage();
    await screen.findByRole("region", { name: "Key metrics" });
    await waitFor(() => expect(cacheTile().textContent).toContain("25%"));
    expect(cacheTile().textContent).toContain("2 of 8 lookups");
    fireEvent.change(screen.getByRole("combobox", { name: "Time period" }), { target: { value: "7" } });
    await waitFor(() => expect(get.mock.calls.some((c) => c[0] === "/api/v1/analytics/cache?period_days=7")).toBe(true));
  });

  it("says there were no cache lookups instead of showing 0%", async () => {
    mockApi({ cache: { exact_hits: 0, semantic_hits: 0, misses: 0 } });
    renderPage();
    await screen.findByRole("region", { name: "Key metrics" });
    await waitFor(() => expect(cacheTile().textContent).toContain("No cache lookups in this period"));
    expect(cacheTile().textContent).not.toContain("%");
  });

  it("does not show the org-wide cache hit rate as a team's", async () => {
    mockApi();
    renderPage();
    await screen.findByRole("region", { name: "Key metrics" });
    fireEvent.change(await screen.findByLabelText("Filter by team"), { target: { value: "t1" } });
    await waitFor(() => expect(cacheTile().textContent).toContain("Not tracked per team"));
    expect(cacheTile().textContent).not.toContain("%");
  });

  it("puts reliability and governance above traffic totals", async () => {
    mockApi();
    renderPage();
    const governance = await screen.findByRole("region", { name: "Reliability and governance" });
    const traffic = screen.getByRole("region", { name: "Key metrics" });
    expect(governance.compareDocumentPosition(traffic) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("charts requests and cost separately, over every day of the period", async () => {
    mockApi();
    renderPage();
    expect(await screen.findByText("Requests per day: 30 days")).toBeTruthy();
    expect(screen.getByText("Cost per day: 30 days")).toBeTruthy();
    fireEvent.change(screen.getByRole("combobox", { name: "Time period" }), { target: { value: "7" } });
    expect(await screen.findByText("Requests per day: 7 days")).toBeTruthy();
  });

  it("leaves entries that cost nothing out of the cost ranking", async () => {
    const data = overview(days(30, { requests: 20, cost: 2 }));
    const free = { model: "github__deploy", provider: "mcp", requests: 1, tokens: 0, cost_usd: 0 };
    mockApi();
    const answer = get.getMockImplementation()!;
    get.mockImplementation(async (path: string, token: string) =>
      path.startsWith("/api/v1/analytics/overview") ? { ...data, by_model: [...data.by_model, free] } : answer(path, token),
    );
    renderPage();
    expect(await screen.findByText("models: openai/gpt-4o-mini")).toBeTruthy();
  });

  it("shows an error when the overview cannot be loaded", async () => {
    mockApi({ failOverview: true });
    renderPage();
    expect(await screen.findByText("Unable to load overview")).toBeTruthy();
    expect(screen.getByText("backend down")).toBeTruthy();
  });
});
