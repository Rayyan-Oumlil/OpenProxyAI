import type { DataClass, RequestLogDetail } from "../api/types";

/** Six months of made-up requests. Every number in the demo is counted from these rows, so the screens always agree. */
export type Row = {
  id: string;
  at: Date;
  model: string;
  provider: string;
  outcome: "ok" | "failed" | "refused" | "flagged";
  promptTokens: number;
  completionTokens: number;
  cost: number;
  latency: number;
  reason: string | null;
  error: string | null;
  dataClass: DataClass;
  cache: "exact" | "semantic" | "miss";
  userId: string;
  teamId: string;
  keyId: string;
  sessionId: string;
};

export const DAY = 86_400_000;
const DAYS = 180;

/** USD per million tokens: prompt, completion. */
const PRICES: Record<string, [number, number]> = {
  "openai/gpt-6.1-sol": [2, 10],
  "openai/gpt-6-luna": [0.1, 0.5],
  "anthropic/claude-sonnet-5-5": [2, 10],
  "mistral/mistral-large-latest": [2, 6],
  "ollama/llama3:70b": [0, 0],
};

export function costOf(model: string, prompt: number, completion: number): number {
  const [input, output] = PRICES[model] ?? PRICES["openai/gpt-6-luna"];
  return (prompt * input + completion * output) / 1_000_000;
}

/** Who sends traffic, how much of it, and what they mostly use. */
const SENDERS = [
  { userId: "u2", teamId: "t1", keyId: "k1", share: 0.4, models: ["openai/gpt-6-luna", "openai/gpt-6-luna", "openai/gpt-6.1-sol"], size: 1 },
  { userId: "u3", teamId: "t2", keyId: "k2", share: 0.25, models: ["anthropic/claude-sonnet-5-5", "openai/gpt-6.1-sol"], size: 4 },
  { userId: "u4", teamId: "t2", keyId: "k2", share: 0.15, models: ["ollama/llama3:70b", "mistral/mistral-large-latest"], size: 3 },
  { userId: "u5", teamId: "t3", keyId: "k3", share: 0.15, models: ["openai/gpt-6-luna", "mistral/mistral-large-latest"], size: 2 },
  { userId: "u1", teamId: "t1", keyId: "k1", share: 0.05, models: ["anthropic/claude-sonnet-5-5"], size: 2 },
];

const REFUSALS = ["pii_detected", "pii_detected", "blocked_keyword", "no_authorized_model", "prompt_injection"];
const FAILURES = ["upstream_timeout: the provider did not answer in 60 seconds", "upstream_error: the provider returned 503", "rate_limited: the provider returned 429"];

/** Small seeded generator (mulberry32): the same demo for everybody. */
export function dice(seed: number): () => number {
  let state = seed;
  return () => {
    state = (state + 0x6d2b79f5) | 0;
    let t = Math.imul(state ^ (state >>> 15), 1 | state);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4_294_967_296;
  };
}

function senderFor(roll: number): (typeof SENDERS)[number] {
  let left = roll;
  return SENDERS.find((sender) => (left -= sender.share) < 0) ?? SENDERS[0];
}

function row(at: Date, id: string, roll: () => number): Row {
  const sender = senderFor(roll());
  const model = sender.models[Math.floor(roll() * sender.models.length)];
  const fate = roll();
  const outcome = fate < 0.035 ? "refused" : fate < 0.055 ? "failed" : fate < 0.07 ? "flagged" : "ok";
  const promptTokens = Math.round((300 + roll() * 2600) * sender.size);
  const answered = outcome === "ok" || outcome === "flagged";
  const completionTokens = answered ? Math.round((80 + roll() * 700) * Math.sqrt(sender.size)) : 0;
  const cacheRoll = roll();
  const cache = !answered || cacheRoll > 0.24 ? "miss" : cacheRoll < 0.15 ? "exact" : "semantic";
  const paid = answered && cache === "miss";
  const classRoll = roll();
  return {
    id, at, model, provider: model.split("/")[0], outcome, promptTokens, completionTokens, cache,
    cost: paid ? costOf(model, promptTokens, completionTokens) : 0,
    latency: outcome === "refused" ? 8 + Math.round(roll() * 14) : cache !== "miss" ? 12 + Math.round(roll() * 25) : 380 + Math.round(roll() ** 3 * 3200),
    reason: outcome === "refused" ? REFUSALS[Math.floor(roll() * REFUSALS.length)] : outcome === "flagged" ? "pii_detected" : null,
    error: outcome === "failed" ? FAILURES[Math.floor(roll() * FAILURES.length)] : null,
    dataClass: outcome === "refused" ? "confidential" : classRoll < 0.6 ? "internal" : classRoll < 0.85 ? "public" : "confidential",
    userId: sender.userId, teamId: sender.teamId, keyId: sender.keyId,
    sessionId: `session-${1 + Math.floor(roll() * 400)}`,
  };
}

/** Newest first. Traffic grows slowly, and weekends are quiet. */
export function makeTraffic(now: Date): Row[] {
  const roll = dice(7);
  const rows: Row[] = [];
  for (let back = DAYS - 1; back >= 0; back -= 1) {
    const midnight = new Date(now.getTime() - back * DAY);
    midnight.setUTCHours(0, 0, 0, 0);
    const weekend = [0, 6].includes(midnight.getUTCDay());
    const count = Math.round((weekend ? 9 : 34) * (1.35 - back / DAYS / 1.6) * (0.8 + roll() * 0.4));
    const seconds = Array.from({ length: count }, () => roll() * DAY).sort((a, b) => a - b);
    for (const offset of seconds) rows.push(row(new Date(midnight.getTime() + offset), `req-${rows.length + 1}`, roll));
  }
  return rows.filter((r) => r.at <= now).reverse();
}

const STATUS = { ok: "success", flagged: "success", failed: "error", refused: "error" } as const;

export function toLog(r: Row): RequestLogDetail {
  const refused = r.outcome === "refused";
  const routed = r.reason === "no_authorized_model";
  const checks = Math.min(6, r.latency);
  const cacheStages = refused ? [] : [{ name: "cache", start_ms: checks + 2, ms: 3 }];
  const upstream = refused || r.cache !== "miss" ? [] : [{ name: "upstream", start_ms: checks + 5, ms: r.latency - checks - 5 }];
  return {
    id: r.id, created_at: r.at.toISOString(), model: r.model, provider: r.provider, status: STATUS[r.outcome],
    status_code: refused ? 403 : r.outcome === "failed" ? 502 : 200,
    prompt_tokens: r.promptTokens, completion_tokens: r.completionTokens, total_tokens: r.promptTokens + r.completionTokens,
    cost_usd: r.cost, latency_ms: r.latency, ttft_ms: r.completionTokens ? Math.round(r.latency * 0.3) : null,
    error_message: refused ? `policy_blocked:${r.reason}` : r.error,
    policy_action: refused ? "block" : r.outcome === "flagged" ? "flag" : "allow", policy_reason: r.reason,
    request_id: r.id, user_id: r.userId, api_key_id: r.keyId, policy_triggered_rules: r.reason ? [r.reason] : null,
    request_metadata: {
      cache: r.cache === "miss" ? "miss" : `${r.cache}_hit`,
      session_id: r.sessionId,
      stages: [{ name: "policy", start_ms: 0, ms: checks }, ...(routed ? [{ name: "route", start_ms: checks, ms: 2 }] : []), ...cacheStages, ...upstream],
      data_class: { class: r.dataClass, source: "detected", entities: r.reason === "pii_detected" ? ["US_SSN"] : [] },
      ...(routed
        ? {
            routing: {
              mode: "enforce", requested: r.model, model: null, reason: "not_authorized:class_too_low",
              authorized: ["ollama/llama3:70b"], excluded: { [r.model]: "class_too_low" },
              explanation: `${r.model} is not approved for confidential data in your organization.`,
            },
          }
        : {}),
    },
  };
}
