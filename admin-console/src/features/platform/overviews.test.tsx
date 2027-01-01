import { fireEvent, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { renderScreen, serve, teardown } from "../../test/screen";
import { DlpOverview } from "../dlp/DlpOverview";
import { FoundryOverview } from "../foundry/FoundryOverview";
import { IntelligenceOverview } from "../intelligence/IntelligenceOverview";

vi.mock("../../state/AuthContext", () => ({ useAuth: () => ({ token: "t", user: { role: "admin" } }) }));

afterEach(teardown);

const figure = async (label: string) => {
  const figures = await screen.findByRole("region", { name: "Key figures" });
  return within(within(figures).getByText(label).closest("article")!);
};

describe("DlpOverview", () => {
  const policy = {
    enforcement_mode: "enforce", pii_detection_enabled: true, pii_entities: [], prompt_injection_detection_enabled: false,
    blocked_keywords: [], response_pii_redact: false, allowed_models: [],
  };
  const row = { id: "r1", rule_name: "Client names", person: "ada@example.com", action_taken: "block", created_at: "2026-12-29T10:00:00Z" };

  it("shows what was stopped, the newest incidents and how many rules are on", async () => {
    serve({
      "/api/v1/analytics/overview": { overview: { policy_blocked_requests: 32, policy_flagged_requests: 14 } },
      "/api/v1/analytics/policy": { by_reason: [{ reason_code: "pii_detected", action: "block", count: 32 }] },
      "/api/v1/dlp/incidents": { items: [row], total: 32 },
      "/api/v1/dlp/rules": [{ id: "d1", enabled: true }, { id: "d2", enabled: false }],
      "/api/v1/dlp/overview": { masked: 7, top_people: [{ person: "ada@example.com", incidents: 9 }] },
      "/api/v1/organizations/current/policy": policy,
    });
    renderScreen(<DlpOverview />);
    expect((await (await figure("Stopped")).findByRole("link", { name: "32" })).getAttribute("href")).toBe("/logs?result=stopped");
    expect(await (await figure("Rules on")).findByText("2")).not.toBeNull();
    expect(await (await figure("Masked before sending")).findByText("7")).not.toBeNull();
    expect((await screen.findByRole("link", { name: /Review Client names/ })).getAttribute("href")).toBe("/incidents/r1");
  });
});

describe("IntelligenceOverview", () => {
  it("reports the share rated helpful from the ratings recorded", async () => {
    serve({
      "/api/v1/scores/summary?group_by=score_name": { groups: [{ group: "thumbs", count: 557, mean: 0.86, min: 0, max: 1 }] },
      "/api/v1/scores/summary?group_by=day": { groups: [{ group: "2026-12-30", count: 10, mean: 0.9, min: 0, max: 1 }, { group: "2026-12-28", count: 4, mean: 0.5, min: 0, max: 1 }] },
      "/api/v1/scores?": [{ id: "s1", value: 0, model: "openai/gpt-4o-mini", comment: "wrong date", created_at: "2026-12-30T10:00:00Z" }],
      "/api/v1/intelligence/insights": { topics: [{ topic: "Claims and renewals", count: 4, share: 1 }], configured: [], labelled: 4, unlabelled: 0 },
    });
    renderScreen(<IntelligenceOverview />);
    expect(await (await figure("Rated helpful")).findByText("86%")).not.toBeNull();
    const bars = within(await screen.findByRole("list", { name: "Share rated helpful per day" })).getAllByRole("listitem");
    expect(bars.map((bar) => bar.textContent)).toEqual([expect.stringContaining("50%"), expect.stringContaining("90%")]);
    expect(await screen.findByText("wrong date")).not.toBeNull();
    expect(screen.getByText("Claims and renewals")).not.toBeNull();
  });
});

describe("FoundryOverview", () => {
  it("counts records, cleaned records and dataset items, and can add synthetic ones", async () => {
    serve({
      "/api/v1/analytics/logs": { items: [], total: 18400 },
      "/api/v1/datasets": [{ id: "d1", name: "support-regressions", description: "Tickets", item_count: 42, created_at: "2026-12-01T00:00:00Z" }],
    });
    renderScreen(<FoundryOverview />);
    expect(await screen.findByText("18,400")).not.toBeNull();
    const silver = screen.getByRole("region", { name: "Silver: cleaned" });
    expect(within(silver).getByText("2,310")).not.toBeNull();
    expect(await within(screen.getByRole("region", { name: "Gold: approved" })).findByText("42")).not.toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Generate synthetic data" }));
    expect(await within(silver).findByText("2,360")).not.toBeNull();
  });
});
