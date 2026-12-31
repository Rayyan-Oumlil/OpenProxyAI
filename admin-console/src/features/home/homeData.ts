import type { PolicyConfigResponse, ProviderKeyResponse, UsageOverview } from "../../api/types";
import { formatCost, formatNumber } from "../../lib/utils";
import { keyState } from "../providers/health";

export interface Checkpoint {
  total: number;
  passed: number;
  flagged: number;
  stopped: number;
  failed: number;
}

/** `failed_requests` from the API includes the refused ones, so they are taken out to leave provider failures. */
export function checkpoint(overview: UsageOverview): Checkpoint {
  const flagged = Math.min(overview.policy_flagged_requests, overview.successful_requests);
  return {
    total: overview.total_requests,
    passed: Math.max(overview.successful_requests - flagged, 0),
    flagged,
    stopped: overview.policy_blocked_requests,
    failed: Math.max(overview.failed_requests - overview.policy_blocked_requests, 0),
  };
}

export type ProtectionState = "Blocking" | "Masking" | "Log only" | "Off";

export interface Protection {
  name: string;
  detail: string;
  state: ProtectionState;
  to: string;
}

function ruleState(mode: string, on: boolean): ProtectionState {
  if (!on || mode === "off") return "Off";
  return mode === "enforce" ? "Blocking" : "Log only";
}

function count(n: number, noun: string): string {
  return `${formatNumber(n)} ${noun}${n === 1 ? "" : "s"}`;
}

/** Only what the organization's own policy and budget say, never a protection the gateway does not apply. */
export function protections(policy: PolicyConfigResponse, budget: string | null | undefined): Protection[] {
  const mode = policy.enforcement_mode;
  const redact = policy.response_pii_redact;
  return [
    {
      name: "Personal data",
      detail: policy.pii_entities.length > 0 ? policy.pii_entities.join(", ").replaceAll("_", " ") : "Every kind the gateway detects",
      state: ruleState(mode, policy.pii_detection_enabled),
      to: "/rules/personal-data",
    },
    {
      name: "Prompt injection",
      detail: "Instructions that try to override the model",
      state: ruleState(mode, Boolean(policy.prompt_injection_detection_enabled)),
      to: "/rules/prompt-injection",
    },
    {
      name: "Blocked keywords",
      detail: count(policy.blocked_keywords.length, "word"),
      state: ruleState(mode, policy.blocked_keywords.length > 0),
      to: "/rules/blocked-words",
    },
    {
      name: "Personal data in answers",
      detail: redact ? "Removed from answers before they are returned" : "Answers are returned as written",
      state: redact && mode !== "off" ? "Masking" : "Off",
      to: "/rules/answers",
    },
    {
      name: "Allowed models",
      detail: policy.allowed_models.length > 0 ? count(policy.allowed_models.length, "model") : "Any model may be used",
      state: ruleState(mode, policy.allowed_models.length > 0),
      to: "/rules/models",
    },
    {
      name: "Company budget",
      detail: budget != null ? `${formatCost(Number(budget))} a month` : "No monthly budget set",
      state: budget != null ? "Blocking" : "Off",
      to: "/budgets",
    },
  ];
}

export interface Attention {
  severity: "High" | "Medium";
  text: string;
  module: string;
  to: string;
}

interface AttentionInput {
  overview: UsageOverview | undefined;
  keys: ProviderKeyResponse[] | undefined;
  budget: string | null | undefined;
  /** Spend since the first of the month. */
  monthSpend: number | undefined;
  periodDays: number;
  nowMs: number;
}

/** A budget is worth raising from this share of it. */
const BUDGET_WARNING = 0.8;

export function attentionItems({ overview, keys, budget, monthSpend, periodDays, nowMs }: AttentionInput): Attention[] {
  const items: Attention[] = [];

  for (const key of keys ?? []) {
    if (keyState(key, nowMs).health !== "down") continue;
    items.push({ severity: "High", text: `The ${key.provider} key ${key.key_alias} is failing`, module: "360 Observability", to: "/provider-health" });
  }

  const limit = budget != null ? Number(budget) : null;
  if (limit != null && monthSpend != null && monthSpend >= limit * BUDGET_WARNING) {
    const spent = monthSpend >= limit;
    items.push({
      severity: spent ? "High" : "Medium",
      text: spent ? "The company budget for this month is used up" : `${formatCost(monthSpend)} of the ${formatCost(limit)} company budget is used`,
      module: "Workforce Governance",
      to: "/budgets",
    });
  }

  if (overview) {
    const { stopped, failed } = checkpoint(overview);
    if (stopped > 0) {
      items.push({
        severity: "Medium",
        text: `${count(stopped, "request")} ${stopped === 1 ? "was" : "were"} stopped by policy in the last ${periodDays} days`,
        module: "Omni DLP",
        to: "/logs?result=stopped",
      });
    }
    if (failed > 0) {
      items.push({
        severity: "Medium",
        text: `${count(failed, "request")} failed at a provider in the last ${periodDays} days`,
        module: "360 Observability",
        to: "/logs?result=failed",
      });
    }
  }

  return items.sort((a, b) => Number(b.severity === "High") - Number(a.severity === "High"));
}
