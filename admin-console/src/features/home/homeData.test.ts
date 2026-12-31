import { describe, expect, it } from "vitest";

import type { PolicyConfigResponse, ProviderKeyResponse, UsageOverview } from "../../api/types";
import { attentionItems, checkpoint, protections } from "./homeData";

const overview = {
  total_requests: 1019,
  successful_requests: 956,
  failed_requests: 63,
  policy_blocked_requests: 32,
  policy_flagged_requests: 21,
} as UsageOverview;

const policy: PolicyConfigResponse = {
  enforcement_mode: "enforce",
  allowed_models: [],
  blocked_keywords: ["titan"],
  pii_detection_enabled: true,
  pii_entities: ["ssn", "email"],
  model_rate_limits: {},
  updated_at: null,
  prompt_injection_detection_enabled: false,
  response_guardrails_enabled: false,
  response_pii_redact: true,
};

const byName = (rows: ReturnType<typeof protections>) => Object.fromEntries(rows.map((r) => [r.name, r.state]));

describe("checkpoint", () => {
  it("splits every request into one of four outcomes that add up to the total", () => {
    const result = checkpoint(overview);
    expect(result).toEqual({ total: 1019, passed: 935, flagged: 21, stopped: 32, failed: 31 });
    expect(result.passed + result.flagged + result.stopped + result.failed).toBe(result.total);
  });

  it("never goes below zero", () => {
    expect(checkpoint({ ...overview, successful_requests: 5, policy_flagged_requests: 9, failed_requests: 0 }).passed).toBe(0);
  });
});

describe("protections", () => {
  it("says what each configured rule really does when policy is enforced", () => {
    expect(byName(protections(policy, "60.00"))).toEqual({
      "Personal data": "Blocking",
      "Prompt injection": "Off",
      "Blocked keywords": "Blocking",
      "Personal data in answers": "Masking",
      "Allowed models": "Off",
      "Company budget": "Blocking",
    });
  });

  it("never claims anything is blocked when policy only records", () => {
    const rows = byName(protections({ ...policy, enforcement_mode: "log_only" }, null));
    expect(rows["Personal data"]).toBe("Log only");
    expect(rows["Blocked keywords"]).toBe("Log only");
    expect(rows["Company budget"]).toBe("Off");
  });

  it("shows every content rule as off when enforcement is off, and keeps the budget, which does not depend on it", () => {
    const rows = byName(protections({ ...policy, enforcement_mode: "off" }, "60"));
    expect(rows["Personal data"]).toBe("Off");
    expect(rows["Blocked keywords"]).toBe("Off");
    expect(rows["Company budget"]).toBe("Blocking");
  });
});

describe("attentionItems", () => {
  const now = Date.UTC(2026, 11, 30);
  const key = { id: "k1", provider: "mistral", key_alias: "europe", is_active: true, circuit_open_until: now / 1000 + 60 } as ProviderKeyResponse;

  it("lists only what the data shows, most urgent first", () => {
    const items = attentionItems({ overview, keys: [key], budget: "60", monthSpend: 50, periodDays: 30, nowMs: now });
    expect(items.map((i) => [i.severity, i.to])).toEqual([
      ["High", "/provider-health"],
      ["Medium", "/budgets"],
      ["Medium", "/logs?result=stopped"],
      ["Medium", "/logs?result=failed"],
    ]);
    expect(items[2].text).toBe("32 requests were stopped by policy in the last 30 days");
  });

  it("raises a spent budget to high", () => {
    const [first] = attentionItems({ overview: undefined, keys: undefined, budget: "60", monthSpend: 61, periodDays: 30, nowMs: now });
    expect(first).toMatchObject({ severity: "High", text: "The company budget for this month is used up" });
  });

  it("is empty when there is nothing to report", () => {
    const quiet = { ...overview, policy_blocked_requests: 0, failed_requests: 0 };
    expect(attentionItems({ overview: quiet, keys: [], budget: null, monthSpend: 0, periodDays: 30, nowMs: now })).toEqual([]);
  });
});
