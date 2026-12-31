import { screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { renderScreen, serve, teardown } from "../../test/screen";
import { BudgetsPage } from "./BudgetsPage";
import { InventoryPage } from "./InventoryPage";

vi.mock("../../state/AuthContext", () => ({ useAuth: () => ({ token: "t", user: { role: "admin" } }) }));

afterEach(teardown);

const teams = [{ id: "t1", name: "Claims", budget_monthly_usd: "20", member_count: 3 }];

describe("BudgetsPage", () => {
  it("shows the company and team budgets against this month's spend", async () => {
    serve({
      "/api/v1/organizations/current": { budget_monthly_usd: "60" },
      "/api/v1/teams": teams,
      "/api/v1/analytics/overview": { overview: { total_cost_usd: 45 }, by_team: [{ team_id: "t1", cost_usd: 5 }] },
    });
    renderScreen(<BudgetsPage />);
    const figures = await screen.findByRole("region", { name: "Key figures" });
    expect(within(figures).getByText("$15.00")).not.toBeNull();
    const row = (await screen.findByText("Claims")).closest("tr")!;
    expect(within(row).getByText("25%")).not.toBeNull();
    expect(screen.getByText(/New requests are refused/)).not.toBeNull();
  });

  it("says there is no company budget instead of showing one of zero", async () => {
    serve({
      "/api/v1/organizations/current": { budget_monthly_usd: null },
      "/api/v1/teams": [],
      "/api/v1/analytics/overview": { overview: { total_cost_usd: 45 }, by_team: [] },
    });
    renderScreen(<BudgetsPage />);
    expect(await screen.findByText("No company budget")).not.toBeNull();
  });
});

describe("InventoryPage", () => {
  const answers = {
    "/api/v1/model-registry": [{ id: "m1", model_id: "openai/gpt-4o", provider: "openai", owner: null, risk_rating: "low", enabled: true }],
    "/api/v1/mcp-servers": [{ id: "s1", name: "github", url: "https://mcp.example", is_active: false }],
    "/api/v1/api-keys": [{ id: "k1", name: "Support assistant", key_prefix: "sk-op-abc", is_active: true }],
  };

  it("lists models, tool servers, application keys, agents and data connectors", async () => {
    serve(answers);
    renderScreen(<InventoryPage />);
    for (const name of ["openai/gpt-4o", "github", "Support assistant", "support-bot", "Claims shared drive"]) expect(await screen.findByText(name)).not.toBeNull();
  });

  it("says which part is missing when one list cannot be read", async () => {
    const { "/api/v1/mcp-servers": _omitted, ...rest } = answers;
    serve(rest);
    renderScreen(<InventoryPage />);
    expect(await screen.findByText("Tool servers could not be loaded, so they are not listed.")).not.toBeNull();
    expect(screen.getByText("openai/gpt-4o")).not.toBeNull();
  });
});
