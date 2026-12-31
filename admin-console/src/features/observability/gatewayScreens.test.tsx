import { screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { renderScreen, serve, teardown } from "../../test/screen";
import { ChannelsPage } from "../gateway/ChannelsPage";
import { RoutingPage } from "../gateway/RoutingPage";
import { PerformancePage } from "./PerformancePage";

vi.mock("../../state/AuthContext", () => ({ useAuth: () => ({ token: "t", user: { role: "admin" } }) }));

afterEach(teardown);

const openai = { id: "p1", provider: "openai", key_alias: "main", is_active: true, health_status: "healthy", latency_p99_ms: 2400, error_rate: 0.012 };

describe("PerformancePage", () => {
  it("shows latency percentiles, the daily trend and each provider", async () => {
    serve({
      "/api/v1/analytics/overview": {
        overview: { total_requests: 100, failed_requests: 5, policy_blocked_requests: 2, avg_latency_ms: 800, p50_latency_ms: 500, p95_latency_ms: 3000, p99_latency_ms: 4200 },
        daily_trend: [{ date: "2026-12-30", requests: 100, avg_latency_ms: 800 }],
      },
      "/api/v1/provider-keys": [openai],
    });
    renderScreen(<PerformancePage />);
    const figures = await screen.findByRole("region", { name: "Key figures" });
    expect(within(figures).getByText("3.1%")).not.toBeNull();
    expect(screen.getByRole("list", { name: "Requests per day" })).not.toBeNull();
    const row = (await screen.findByText("openai")).closest("tr")!;
    expect(within(row).getByText("1.2%")).not.toBeNull();
  });
});

describe("RoutingPage", () => {
  it("says how models are chosen today and where to change it", async () => {
    serve({
      "/api/v1/organizations/current/policy": { routing_mode: "log_only", max_risk_rating: "medium", routing_quality_signal: "off" },
      "/api/v1/analytics/cache": { exact_hits: 0, semantic_hits: 0, misses: 0 },
      "/api/v1/provider-keys": [openai],
    });
    renderScreen(<RoutingPage />);
    expect(await screen.findByText("Preview: records what would change, refuses nothing")).not.toBeNull();
    expect(screen.getByRole("link", { name: "Edit in Policy" }).getAttribute("href")).toBe("/policy");
  });
});

describe("ChannelsPage", () => {
  it("counts what is connected and shows how far the extensions reach", async () => {
    serve({
      "/api/v1/api-keys": [{ id: "k1", is_active: true }, { id: "k2", is_active: false }],
      "/api/v1/mcp-servers": [{ id: "s1", is_active: true }],
    });
    renderScreen(<ChannelsPage />);
    expect(await screen.findByText("1 active key, 1 tool server")).not.toBeNull();
    const extension = screen.getByRole("article", { name: "Browser extension" });
    expect(within(extension).getByText("38 of 42 computers")).not.toBeNull();
  });
});
