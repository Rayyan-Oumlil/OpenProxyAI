import { screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { renderScreen, serve, teardown } from "../../test/screen";
import { ReportsPage } from "./ReportsPage";

vi.mock("../../state/AuthContext", () => ({ useAuth: () => ({ token: "t", user: { role: "admin" } }) }));

afterEach(teardown);

describe("ReportsPage", () => {
  it("reports the week's recorded figures beside the other areas", async () => {
    serve({
      "/api/v1/analytics/overview": {
        overview: { total_requests: 1019, policy_blocked_requests: 32, policy_flagged_requests: 21, total_cost_usd: 7.61 },
      },
    });
    renderScreen(<ReportsPage />);
    const row = async (name: string) => within((await screen.findByText(name)).closest("tr")!);
    expect((await row("Usage")).getByText("1,019 requests")).not.toBeNull();
    expect((await row("Policy")).getByText("32 stopped, 21 flagged")).not.toBeNull();
    expect((await row("Security")).getByText("4 alerts")).not.toBeNull();
    expect((screen.getByRole("button", { name: "Send to the board list" }) as HTMLButtonElement).disabled).toBe(false);
  });
});
