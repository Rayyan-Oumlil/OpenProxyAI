import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { apiClient } from "../../api/client";
import { PlatformPage } from "./PlatformPage";
import { ProductHome } from "./ProductHome";

vi.mock("../../state/AuthContext", () => ({ useAuth: () => ({ token: "t" }) }));

const ORG = "/api/v1/organizations/current";

/** Answers by path prefix; anything not listed fails like a broken endpoint would. */
function serve(answers: Record<string, unknown>) {
  return vi.spyOn(apiClient, "get").mockImplementation(async (path: string) => {
    const hit = Object.keys(answers).find((prefix) => path.startsWith(prefix));
    if (!hit) throw new Error("boom");
    return answers[hit];
  });
}

function renderAt(path: string) {
  return render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/" element={<h1>Gateway dashboard</h1>} />
          <Route path="/platform" element={<PlatformPage />} />
          <Route path="/logs" element={<h1>/logs</h1>} />
          <Route path="/eval-runs" element={<h1>/eval-runs</h1>} />
          <Route path="/p/:productKey" element={<ProductHome />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const overview = {
  total_requests: 1200,
  failed_requests: 30,
  policy_blocked_requests: 12,
  total_cost_usd: 42.5,
  p95_latency_ms: 900,
  avg_latency_ms: 400,
};
const analytics = {
  overview,
  by_model: [{ model: "openai/gpt-4o", requests: 1200, tokens: 10, cost_usd: 42.5 }],
  by_user: [],
  by_key: [],
  by_team: [],
  daily_trend: [],
  generated_at: "2026-12-30T00:00:00Z",
};

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("PlatformPage", () => {
  it("shows all eight modules with an honest status", async () => {
    serve({ [ORG]: { modules: ["governance", "ai_factory"] } });
    renderAt("/platform");
    expect(screen.getAllByRole("article")).toHaveLength(8);
    const card = (name: string) => screen.getByRole("article", { name });
    expect(await within(card("360 Observability")).findByText("Not in your plan")).not.toBeNull();
    expect(within(card("Workforce Governance")).getByText("Available")).not.toBeNull();
    expect(within(card("AI Detection and Response")).getByText("Planned")).not.toBeNull();
  });
});

describe("ProductHome", () => {
  it.each([
    [
      "dlp",
      "Omni DLP",
      { "/api/v1/analytics/overview": analytics, "/api/v1/analytics/policy": { by_reason: [{ reason_code: "pii_detected", action: "block", count: 12 }] } },
      "PII detected",
    ],
    ["conversation_intelligence", "Conversation Intelligence", { "/api/v1/scores/summary": { groups: [{ group: "helpfulness", count: 4, mean: 0.75, min: 0, max: 1 }] } }, "helpfulness"],
    ["knowledge_foundry", "Knowledge Foundry", { "/api/v1/datasets": [{ id: "d1", name: "support answers", description: null, item_count: 20, created_at: "2026-12-01T00:00:00Z" }] }, "support answers"],
  ])("shows real data for %s", async (key, title, answers, expected) => {
    serve(answers);
    renderAt(`/p/${key}`);
    expect(screen.getByRole("heading", { level: 1, name: title })).not.toBeNull();
    expect((await screen.findAllByText(expected)).length).toBeGreaterThan(0);
  });

  it("says so when there is nothing yet", async () => {
    serve({ "/api/v1/datasets": [] });
    renderAt("/p/knowledge_foundry");
    expect(await screen.findByText("No datasets yet")).not.toBeNull();
  });

  it("shows an error, not zeros, when the data cannot be loaded", async () => {
    serve({});
    renderAt("/p/dlp");
    expect(await screen.findByRole("alert")).not.toBeNull();
    expect(screen.queryByText("$0.00")).toBeNull();
  });

  it.each([
    ["observability", "/logs"],
    ["assurance", "/eval-runs"],
  ])("sends %s to the page it opens on", (key, home) => {
    serve({});
    renderAt(`/p/${key}`);
    expect(screen.getByRole("heading", { name: home })).not.toBeNull();
  });

  it("sends an unknown product back to the gateway", () => {
    serve({});
    renderAt("/p/nope");
    expect(screen.getByRole("heading", { name: "Gateway dashboard" })).not.toBeNull();
  });
});
