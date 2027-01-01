import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { apiClient } from "../../api/client";
import { renderScreen, serve, teardown } from "../../test/screen";
import { BudgetsPage } from "./BudgetsPage";
import { InventoryPage } from "./InventoryPage";

vi.mock("../../state/AuthContext", () => ({ useAuth: () => ({ token: "t", user: { role: "admin" } }) }));

afterEach(teardown);

const line = (scope: string, id: string, name: string, spent: number, limit: number | null) => ({
  scope, id, name, spent_usd: spent, limit_usd: limit, share: limit ? spent / limit : null, state: limit && spent >= limit ? "over" : "ok",
});

const budgets = { company: line("company", "o1", "Northwind", 45, 60), teams: [line("team", "t1", "Claims", 5, 20)], people: [line("person", "u1", "ada@example.com", 9, null)] };

describe("BudgetsPage", () => {
  it("shows the company, team and personal budgets against this month's spend", async () => {
    serve({ "/api/v1/budgets": budgets });
    renderScreen(<BudgetsPage />);
    const figures = await screen.findByRole("region", { name: "Key figures" });
    expect(within(figures).getByText("$15.00")).not.toBeNull();
    const table = await screen.findByRole("table", { name: "Team budgets" });
    expect(within(within(table).getByText("Claims").closest("tr")!).getByText("25%")).not.toBeNull();
    const people = screen.getByRole("table", { name: "Personal budgets" });
    expect(within(people).getByText("ada@example.com")).not.toBeNull();
    expect(screen.getByText(/New requests are refused/)).not.toBeNull();
  });

  it("says there is no company budget instead of showing one of zero", async () => {
    serve({ "/api/v1/budgets": { ...budgets, company: line("company", "o1", "Northwind", 45, null) } });
    renderScreen(<BudgetsPage />);
    expect(await screen.findByText("No company budget")).not.toBeNull();
  });

  it("sets and removes a limit", async () => {
    serve({ "/api/v1/budgets": budgets });
    const put = vi.spyOn(apiClient, "put").mockResolvedValue({});
    renderScreen(<BudgetsPage />);
    fireEvent.change(await screen.findByLabelText("Whose budget"), { target: { value: "person/u1" } });
    fireEvent.change(screen.getByLabelText("Monthly limit in dollars"), { target: { value: "25" } });
    fireEvent.click(screen.getByRole("button", { name: "Save limit" }));
    await waitFor(() => expect(put).toHaveBeenCalledWith("/api/v1/budgets/person/u1", { limit_usd: 25 }, "t"));
    fireEvent.change(screen.getByLabelText("Monthly limit in dollars"), { target: { value: "" } });
    fireEvent.click(screen.getByRole("button", { name: "Save limit" }));
    await waitFor(() => expect(put).toHaveBeenCalledWith("/api/v1/budgets/person/u1", { limit_usd: null }, "t"));
  });
});

describe("InventoryPage", () => {
  const answers = {
    "/api/v1/model-registry": [{ id: "m1", model_id: "openai/gpt-4o", provider: "openai", owner: null, risk_rating: "low", enabled: true }],
    "/api/v1/mcp-servers": [{ id: "s1", name: "github", url: "https://mcp.example", is_active: false }],
    "/api/v1/api-keys": [{ id: "k1", name: "Support assistant", key_prefix: "sk-op-abc", is_active: true }],
    "/api/v1/agents": { agents: [{ id: "a1", name: "support-bot", owner: "", purpose: "Answer tickets", state: "healthy" }] },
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
