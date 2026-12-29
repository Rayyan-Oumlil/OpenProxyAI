import type { DataClass, ModelRegistryEntry, PolicyConfigRequest, PolicyPreviewRequest, PolicyPreviewResponse } from "../api/types";

/** A small copy of the gateway's rules, so the demo reacts to what a visitor types and to the settings they change. */
const RANK: Record<DataClass, number> = { public: 0, internal: 1, confidential: 2, secret: 3 };
const RISK = { low: 0, medium: 1, high: 2 };
const KINDS: Array<[entity: string, looksLike: RegExp, dataClass: DataClass]> = [
  ["US_SSN", /\b\d{3}-\d{2}-\d{4}\b/, "confidential"],
  ["CREDIT_CARD", /\b(?:\d[ -]?){15}\d\b/, "confidential"],
  ["EMAIL_ADDRESS", /\b[\w.+-]+@[\w-]+\.\w+/, "internal"],
];

export const cleared = (model: ModelRegistryEntry, dataClass: DataClass): boolean => RANK[model.max_data_class] >= RANK[dataClass];

export function classify(text: string, policy: PolicyConfigRequest, declared?: DataClass): PolicyPreviewResponse["data_class"] {
  const found = policy.pii_detection_enabled ? KINDS.filter(([entity, looksLike]) => (policy.pii_entities ?? []).includes(entity) && looksLike.test(text)) : [];
  const highest = found.reduce<DataClass>((top, [, , c]) => (RANK[c] > RANK[top] ? c : top), policy.default_data_class ?? "internal");
  if (declared && RANK[declared] >= RANK[highest]) return { class: declared, source: "header", entities: found.map(([entity]) => entity) };
  return { class: highest, source: found.length ? "detected" : "default", entities: found.map(([entity]) => entity) };
}

function whyNot(model: ModelRegistryEntry, dataClass: DataClass, policy: PolicyConfigRequest): string | null {
  if (!model.enabled) return "disabled";
  if (!model.provider_key_id) return "no_key";
  if (policy.allowed_models?.length && !policy.allowed_models.includes(model.model_id)) return "not_allowed_by_policy";
  if (!cleared(model, dataClass)) return "class_too_low";
  if (RISK[model.risk_rating] > RISK[policy.max_risk_rating ?? "high"]) return "risk";
  return null;
}

export function preview(request: PolicyPreviewRequest, policy: PolicyConfigRequest, models: ModelRegistryEntry[]): PolicyPreviewResponse {
  const text = request.messages.map((m) => m.content).join("\n");
  const data = classify(text, policy, request.data_class);
  const verdicts = models.map((m) => [m.model_id, whyNot(m, data.class, policy)] as const);
  const authorized = verdicts.filter(([, why]) => !why).map(([id]) => id);
  const excluded = Object.fromEntries(verdicts.flatMap(([id, why]) => (why ? [[id, why]] : [])));
  const known = verdicts.some(([id]) => id === request.model);
  const allowed = authorized.includes(request.model);
  const reason = allowed ? "authorized" : known ? `not_authorized:${excluded[request.model]}` : "not_in_registry";

  const keyword = (policy.blocked_keywords ?? []).find((word) => text.toLowerCase().includes(word.toLowerCase()));
  const on = policy.enforcement_mode !== "off";
  const refused = Boolean(keyword) && policy.enforcement_mode === "enforce";
  const mode = policy.routing_mode ?? "off";
  const verdict = refused ? "blocked_by_policy" : allowed || mode === "off" ? "allowed" : mode === "enforce" ? "blocked_by_routing" : "would_block_if_enforced";
  return {
    verdict, data_class: data,
    policy: {
      mode: policy.enforcement_mode ?? "off", allowed: !refused, action: refused ? "block" : keyword && on ? "flag" : "allow", reason_code: keyword && on ? "blocked_keyword" : null,
      detail: null, triggered_rules: keyword && on ? ["blocked_keyword"] : [], explanation: refused ? "This request contains a word your organization does not allow." : null,
    },
    routing: {
      current_mode: mode, requested: request.model, model: allowed ? request.model : null, reason, authorized, excluded, key_alias: null,
      explanation: allowed ? null : known ? `${request.model} is not approved for ${data.class} data in your organization.` : `${request.model} is not in your organization's model registry.`,
    },
    fallback: request.fallback_model
      ? { model: request.fallback_model, authorized: authorized.includes(request.fallback_model), reason: authorized.includes(request.fallback_model) ? "authorized" : (excluded[request.fallback_model] ?? "not_in_registry") }
      : null,
    not_evaluated: ["rate_limit", "budget", "cache", "upstream"],
  };
}

/** Why the gateway would refuse, as the caller reads it, or null. */
export function refusal(result: PolicyPreviewResponse): string | null {
  if (result.verdict === "blocked_by_policy") return result.policy.explanation ?? "Blocked by policy.";
  if (result.verdict === "blocked_by_routing") return result.routing.explanation ?? "No authorized model.";
  return null;
}
