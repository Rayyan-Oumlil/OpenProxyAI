import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { apiClient } from "../api/client";
import { ConfirmProvider } from "../components/ui/ConfirmDialog";
import { renderScreen, serve, teardown } from "../test/screen";
import { GovernanceFigures } from "./dashboard/GovernanceFigures";
import { GetStartedPage } from "./home/GetStartedPage";
import { PerformancePage } from "./observability/PerformancePage";
import { IntegrationsPage } from "./settings/IntegrationsPage";

vi.mock("../state/AuthContext", () => ({ useAuth: () => ({ token: "t", user: { role: "admin" } }) }));

afterEach(teardown);

const points = (...values: number[]) => values.map((value, i) => ({ at: `2026-12-0${i + 1}T00:00:00`, value }));

describe("screens read what the gateway counted", () => {
  it("performance shows the hours and the failures per day", async () => {
    const byHour = Array.from({ length: 24 }, (_, h) => (h === 9 ? 4 : 0));
    serve({
      "/api/v1/analytics/performance": { bucket: "day", by_hour: byHour, latency_ms: points(100), failures: points(2), providers: [] },
      "/api/v1/analytics/overview": { overview: { total_requests: 4, failed_requests: 2, policy_blocked_requests: 0 }, daily_trend: [] },
      "/api/v1/provider-keys": [],
    });
    renderScreen(<PerformancePage />);
    const hours = await screen.findByRole("list", { name: "Requests by hour of day" });
    expect(within(hours).getByText("09:00: 4")).not.toBeNull();
    expect(within(screen.getByRole("list", { name: "Failures per day" })).getByText("1 Dec: 2")).not.toBeNull();
  });

  it("governance says how cost per request moved", async () => {
    serve({ "/api/v1/overview/governance": { cost_per_request_change: 0.25, budget_share: 0.4 } });
    renderScreen(<GovernanceFigures users={1} models={[]} requests={10} cost={5} budget={100} periodDays={30} />);
    expect(await screen.findByText("25% more than the 30 days before")).not.toBeNull();
    expect(screen.getByText("40% used this month")).not.toBeNull();
  });

  it("get started asks the gateway which steps are done", async () => {
    serve({ "/api/v1/setup/progress": { has_provider_key: true, has_api_key: false, has_request: false }, "/api/v1/teams": [] });
    renderScreen(<GetStartedPage />);
    const steps = await screen.findByRole("list", { name: "Setup steps" });
    await waitFor(() => expect(within(steps).getByText(/Connect a provider/).closest("li")!.getAttribute("data-done")).toBe("true"));
    expect(within(steps).getByText(/Create a key/).closest("li")!.getAttribute("data-done")).toBeNull();
  });

  it("integrations sends a test event and reports the answer", async () => {
    serve({ "/api/v1/organizations/current/webhooks/deliveries": [], "/api/v1/organizations/current/webhooks": { url: "https://x.example", events: [], enabled: true } });
    const post = vi.spyOn(apiClient, "post").mockResolvedValue({ status: "failed", http_status: 500 });
    renderScreen(
      <ConfirmProvider>
        <IntegrationsPage />
      </ConfirmProvider>,
    );
    fireEvent.click(await screen.findByRole("button", { name: "Send a test event" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith("/api/v1/organizations/current/webhooks/test", {}, "t"));
    expect(await screen.findByText("The test event was not accepted (HTTP 500).")).not.toBeNull();
  });
});
