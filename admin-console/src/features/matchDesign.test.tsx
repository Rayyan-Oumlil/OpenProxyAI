import { fireEvent, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ConfirmProvider } from "../components/ui/ConfirmDialog";
import { renderScreen, serve, teardown } from "../test/screen";
import { GovernanceFigures } from "./dashboard/GovernanceFigures";
import { EvalRunsPage } from "./evaluation/EvalRunsPage";
import { ScoresPage } from "./evaluation/ScoresPage";
import { ApiKeysPage } from "./keys/ApiKeysPage";
import { ModelRegistryPage } from "./modelregistry/ModelRegistryPage";
import { TeamsPage } from "./teams/TeamsPage";
import { UsersRolesPage } from "./users/UsersRolesPage";

vi.mock("../state/AuthContext", () => ({ useAuth: () => ({ token: "t", user: { id: "me", role: "admin" } }) }));

afterEach(teardown);

const page = (element: React.ReactElement) => renderScreen(<ConfirmProvider>{element}</ConfirmProvider>);
const user = (id: string, role: string) => ({ id, email: `${id}@example.com`, name: null, role, is_active: true, created_at: "2026-06-28T00:00:00Z" });
const usage = (extra: object) => ({ overview: {}, by_model: [], by_user: [], by_key: [], by_team: [], daily_trend: [], ...extra });

describe("Workforce Governance", () => {
  it("counts who and what was used, each figure opening its page", async () => {
    page(<GovernanceFigures users={3} models={[{ provider: "openai" }, { provider: "openai" }]} requests={100} cost={2} budget={60} />);
    const figures = screen.getByRole("region", { name: "Usage" });
    expect(within(figures).getByRole("link", { name: "3" }).getAttribute("href")).toBe("/users-roles");
    expect(within(figures).getByRole("link", { name: "$0.0200" }).getAttribute("href")).toBe("/analytics-query");
    expect(within(figures).getByText("1 provider")).not.toBeNull();
  });
});

describe("Scores", () => {
  it("compares how helpful each model was rated", async () => {
    serve({
      "/api/v1/scores/summary?group_by=model": { groups: [{ group: "openai/gpt-4o", count: 40, mean: 0.89, min: 0, max: 1 }] },
      "/api/v1/scores/summary": { groups: [] },
      "/api/v1/scores?": [],
    });
    page(<ScoresPage />);
    const panel = await screen.findByRole("region", { name: "Rated helpful, by model" });
    expect(await within(panel).findByText("89%")).not.toBeNull();
  });
});

describe("Eval runs", () => {
  it("sums up the runs and shows the gate a prompt has to pass", async () => {
    const run = (id: string, model: string, rate: number) => ({ id, candidate_model: model, status: "completed", pass_rate: rate, total_items: 4, completed_items: 4, cost_usd: 0.1, max_cost_usd: 1, created_at: "2026-12-01T00:00:00Z" });
    serve({
      "/api/v1/eval-runs": [run("r1", "openai/gpt-4o", 0.91), run("r2", "openai/gpt-4o-mini", 0.83)],
      "/api/v1/organizations/current/policy": { prompt_promotion_gate: true, prompt_gate_min_pass_rate: 0.85, prompt_gate_min_items: 10 },
    });
    page(<EvalRunsPage />);
    const figures = await screen.findByRole("region", { name: "Key figures" });
    expect(await within(figures).findByText("91%")).not.toBeNull();
    const gate = await screen.findByRole("region", { name: "Release gate" });
    expect(await within(gate).findByText("85%")).not.toBeNull();
    expect(within(gate).getByText("On")).not.toBeNull();
  });
});

describe("Users", () => {
  it("counts people by role and narrows the list by search", async () => {
    serve({ "/api/v1/users": [user("ada", "admin"), user("bo", "developer"), user("cy", "developer")] });
    page(<UsersRolesPage />);
    const figures = await screen.findByRole("region", { name: "Key figures" });
    expect(within(within(figures).getByText("Developers").closest("article")!).getByText("2")).not.toBeNull();
    fireEvent.change(await screen.findByRole("searchbox", { name: "Search people" }), { target: { value: "bo@" } });
    expect(screen.queryByText("cy@example.com")).toBeNull();
  });
});

describe("API keys", () => {
  it("shows what each key was used for and spent", async () => {
    serve({
      "/api/v1/api-keys": [{ id: "k1", name: "Support assistant", key_prefix: "opai_1", is_active: true, team_id: null, created_at: "2026-07-03T00:00:00Z" }],
      "/api/v1/teams": [],
      "/api/v1/analytics/overview": usage({ by_key: [{ api_key_id: "k1", requests: 450, cost_usd: 1.44 }] }),
    });
    page(<ApiKeysPage />);
    const row = (await screen.findByText("Support assistant")).closest("tr")!;
    expect(await within(row).findByText("450")).not.toBeNull();
    expect(within(row).getByText("$1.44")).not.toBeNull();
  });
});

describe("Teams", () => {
  it("shows each team's budget and recent spend together", async () => {
    serve({
      "/api/v1/teams": [{ id: "t1", name: "Customer support", budget_monthly_usd: "20", member_count: 2, created_at: "2026-07-01T00:00:00Z" }],
      "/api/v1/analytics/overview": usage({ by_team: [{ team_id: "t1", cost_usd: 1.44 }] }),
    });
    page(<TeamsPage />);
    const card = await screen.findByRole("article", { name: "Customer support" });
    expect(within(card).getByText("$20.00")).not.toBeNull();
    expect(await within(card).findByText("$1.44")).not.toBeNull();
    expect(within(card).getByText("2 members")).not.toBeNull();
  });
});

describe("Model registry", () => {
  it("says how many enabled models are cleared for each kind of data", async () => {
    const model = (id: string, cleared: string) => ({
      id, model_id: `openai/${id}`, provider: "openai", provider_key_id: null, max_data_class: cleared, regions: ["us"], risk_rating: "low",
      retention_days: 30, trains_on_data: false, capabilities: [], cost_tier: null, owner: null, enabled: true, created_at: "2026-07-01T00:00:00Z", updated_at: "2026-07-01T00:00:00Z",
    });
    serve({ "/api/v1/model-registry": [model("a", "confidential"), model("b", "internal")], "/api/v1/provider-keys": [] });
    page(<ModelRegistryPage />);
    const figures = await screen.findByRole("region", { name: "Key figures" });
    const figure = (label: string) => within(within(figures).getByText(label).closest("article")!);
    expect(await figure("Internal").findByText("2")).not.toBeNull();
    expect(figure("Confidential").getByText("1")).not.toBeNull();
    expect(screen.getByText("No model here trains on your data.")).not.toBeNull();
  });
});
