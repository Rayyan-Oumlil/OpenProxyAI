import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { apiClient } from "../../api/client";
import { renderScreen, serve, teardown } from "../../test/screen";
import { IncidentsPage } from "./IncidentsPage";
import { RulePage } from "./RulePage";
import { RulesPage } from "./RulesPage";

vi.mock("../../state/AuthContext", () => ({ useAuth: () => ({ token: "t", user: { role: "admin" } }) }));

afterEach(teardown);

const LOGS = "/api/v1/analytics/logs";
const entry = (id: string, at: string, action: string, reason: string) => ({ id, created_at: at, model: "openai/gpt-4o", policy_action: action, policy_reason: reason });

const incidents = {
  [`${LOGS}?policy_action=block`]: { items: [entry("b1", "2026-12-29T21:20:00Z", "block", "pii_detected")], total: 1 },
  [`${LOGS}?policy_action=log_only`]: { items: [entry("f1", "2026-12-30T08:00:00Z", "log_only", "blocked_keyword")], total: 1 },
};

const policy = {
  enforcement_mode: "log_only",
  allowed_models: [],
  blocked_keywords: ["titan"],
  pii_detection_enabled: true,
  pii_entities: ["ssn"],
  prompt_injection_detection_enabled: false,
  response_pii_redact: false,
};

describe("IncidentsPage", () => {
  it("lists stopped and flagged requests together, newest first", async () => {
    serve(incidents);
    renderScreen(<IncidentsPage />);
    await screen.findByText("PII detected");
    const rows = screen.getAllByRole("row").slice(1);
    expect(within(rows[0]).getByText("Blocked keyword")).not.toBeNull();
    expect(within(rows[1]).getByText("PII detected")).not.toBeNull();
  });

  it("opens one over the list and marks it reviewed", async () => {
    serve({ ...incidents, [`${LOGS}/b1`]: { ...entry("b1", "2026-12-29T21:20:00Z", "block", "pii_detected"), policy_triggered_rules: ["ssn"], total_tokens: 0, cost_usd: 0 } });
    renderScreen(<IncidentsPage />, "/incidents/b1", "/incidents/:id");
    const panel = await screen.findByRole("dialog");
    expect(await within(panel).findByText("ssn")).not.toBeNull();
    fireEvent.click(within(panel).getByRole("button", { name: "Close incident" }));
    expect(await within(panel).findByRole("button", { name: "Reopen incident" })).not.toBeNull();
    expect(within(panel).getByText("Closed")).not.toBeNull();
    expect(within(panel).getByRole("link", { name: "Open full trace" }).getAttribute("href")).toBe("/logs/b1");
  });
});

describe("RulesPage", () => {
  it("shows what each rule does under the current policy", async () => {
    serve({ "/api/v1/organizations/current/policy": policy });
    renderScreen(<RulesPage />);
    const row = (await screen.findByText("Personal data")).closest("tr")!;
    expect(within(row).getByText("Log only")).not.toBeNull();
  });

  it("tries a sentence against the real policy", async () => {
    serve({ "/api/v1/organizations/current/policy": policy });
    const post = vi.spyOn(apiClient, "post").mockResolvedValue({
      verdict: "would_block_if_enforced",
      data_class: { class: "secret", entities: ["ssn"] },
      policy: { explanation: "The prompt holds a Social Security number.", triggered_rules: ["ssn"] },
    });
    renderScreen(<RulesPage />);
    fireEvent.change(await screen.findByRole("textbox", { name: "Sentence to test" }), { target: { value: "My SSN is 123-45-6789" } });
    fireEvent.click(screen.getByRole("button", { name: "Test" }));
    expect(await screen.findByText("Sent today, stopped if enforced")).not.toBeNull();
    await waitFor(() =>
      expect(post).toHaveBeenCalledWith("/api/v1/policy/preview", { model: "openai/gpt-4o-mini", messages: [{ role: "user", content: "My SSN is 123-45-6789" }] }, "t"),
    );
  });
});

describe("RulePage", () => {
  it("shows one rule's settings and where to change them", async () => {
    serve({ "/api/v1/organizations/current/policy": policy });
    renderScreen(<RulePage />, "/rules/blocked-words", "/rules/:ruleId");
    expect(await screen.findByRole("heading", { level: 1, name: "Blocked keywords" })).not.toBeNull();
    expect(screen.getByText("titan")).not.toBeNull();
    expect(screen.getByRole("link", { name: "Edit in Policy" }).getAttribute("href")).toBe("/policy");
  });

  it("says so when there is no such rule", async () => {
    serve({ "/api/v1/organizations/current/policy": policy });
    renderScreen(<RulePage />, "/rules/nope", "/rules/:ruleId");
    expect(await screen.findByText("No such rule")).not.toBeNull();
  });
});
