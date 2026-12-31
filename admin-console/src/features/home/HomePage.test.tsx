import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { apiClient } from "../../api/client";
import { HomePage } from "./HomePage";

const auth = vi.hoisted(() => ({ role: "admin" }));
vi.mock("../../state/AuthContext", () => ({ useAuth: () => ({ token: "t", user: { role: auth.role } }) }));

const overview = {
  total_requests: 1019,
  successful_requests: 956,
  failed_requests: 63,
  policy_blocked_requests: 32,
  policy_flagged_requests: 21,
  total_cost_usd: 12,
};

const policy = {
  enforcement_mode: "enforce",
  allowed_models: [],
  blocked_keywords: [],
  pii_detection_enabled: true,
  pii_entities: ["ssn"],
  response_pii_redact: false,
};

function serve(extra: Record<string, unknown> = {}) {
  const answers: Record<string, unknown> = {
    "/api/v1/analytics/overview": { overview, generated_at: "2026-12-30T00:00:00Z" },
    "/api/v1/organizations/current/policy": policy,
    "/api/v1/organizations/current": { budget_monthly_usd: null, modules: ["dlp"] },
    "/api/v1/provider-keys": [],
    ...extra,
  };
  return vi.spyOn(apiClient, "get").mockImplementation(async (path: string) => {
    const hit = Object.keys(answers)
      .sort((a, b) => b.length - a.length)
      .find((prefix) => path.startsWith(prefix));
    if (!hit) throw new Error("boom");
    return answers[hit];
  });
}

function renderHome() {
  return render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter>
        <HomePage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  auth.role = "admin";
  window.localStorage.clear();
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("HomePage", () => {
  it("shows what happened to every request, each number opening those requests for the same days", async () => {
    serve();
    renderHome();
    const panel = await screen.findByRole("region", { name: /1,019 requests reached the checkpoint/ });
    const href = (name: string) => within(panel).getByRole("link", { name }).getAttribute("href");
    expect(href("935")).toBe("/logs?result=passed&start_date=2026-12-01");
    expect(href("21")).toBe("/logs?result=flagged&start_date=2026-12-01");
    expect(href("32")).toBe("/logs?result=stopped&start_date=2026-12-01");
    expect(href("31")).toBe("/logs?result=failed&start_date=2026-12-01");
  });

  it("lists what needs attention and what the policy is protecting", async () => {
    serve();
    renderHome();
    expect(await screen.findByText("32 requests were stopped by policy in the last 30 days")).not.toBeNull();
    const protecting = await screen.findByRole("region", { name: "What is protecting you now" });
    expect(await within(protecting).findByText("Blocking")).not.toBeNull();
    expect(within(protecting).getByRole("link", { name: "Personal data" }).getAttribute("href")).toBe("/rules/personal-data");
  });

  it("points rules at the policy page when the plan has no DLP module", async () => {
    serve({ "/api/v1/organizations/current": { budget_monthly_usd: null, modules: [] } });
    renderHome();
    const link = await screen.findByRole("link", { name: "Personal data" });
    await waitFor(() => expect(link.getAttribute("href")).toBe("/policy"));
  });

  it("asks for the chosen number of days", async () => {
    const get = serve();
    renderHome();
    fireEvent.change(screen.getByRole("combobox", { name: "Time period" }), { target: { value: "7" } });
    await waitFor(() => expect(get.mock.calls.some(([path]) => path === "/api/v1/analytics/overview?period_days=7")).toBe(true));
  });

  it("says nothing needs you only when it could check", async () => {
    serve({ "/api/v1/analytics/overview": { overview: { ...overview, policy_blocked_requests: 0, failed_requests: 0 }, generated_at: "2026-12-30T00:00:00Z" } });
    renderHome();
    expect(await screen.findByText("Nothing needs you right now.")).not.toBeNull();
  });

  it("does not claim all is well when provider keys cannot be read", async () => {
    serve({
      "/api/v1/analytics/overview": { overview: { ...overview, policy_blocked_requests: 0, failed_requests: 0 }, generated_at: "2026-12-30T00:00:00Z" },
    });
    const get = vi.mocked(apiClient.get);
    const answer = get.getMockImplementation()!;
    get.mockImplementation(async (path: string, token: string) => {
      if (path.startsWith("/api/v1/provider-keys")) throw new Error("403");
      return answer(path, token);
    });
    renderHome();
    expect(await screen.findByText("Provider keys could not be checked.")).not.toBeNull();
    expect(screen.queryByText("Nothing needs you right now.")).toBeNull();
  });

  it("shows an error, not an empty day, when the figures cannot be loaded", async () => {
    serve({ "/api/v1/analytics/overview": undefined });
    vi.mocked(apiClient.get).mockRejectedValue(new Error("down"));
    renderHome();
    expect((await screen.findAllByRole("alert")).length).toBeGreaterThan(0);
    expect(screen.queryByText("Nothing needs you right now.")).toBeNull();
  });
});
