import type { AnalyticsResponse, CacheAnalyticsResponse, PolicyAnalyticsResponse } from "../api/types";
import { costOf, DAY, type Row } from "./traffic";

type Totals = { requests: number; tokens: number; cost_usd: number };
export type Names = { users: Map<string, string>; teams: Map<string, string>; keys: Map<string, { name: string | null; key_prefix: string }> };

const day = (r: Row): string => r.at.toISOString().slice(0, 10);

export function groupBy<K>(rows: Row[], key: (r: Row) => K): Map<K, Row[]> {
  const groups = new Map<K, Row[]>();
  for (const r of rows) {
    const group = groups.get(key(r));
    if (group) group.push(r);
    else groups.set(key(r), [r]);
  }
  return groups;
}

const sum = (rows: Row[], of: (r: Row) => number): number => rows.reduce((total, r) => total + of(r), 0);
const mean = (rows: Row[], of: (r: Row) => number): number => (rows.length ? sum(rows, of) / rows.length : 0);
const totals = (rows: Row[]): Totals => ({ requests: rows.length, tokens: sum(rows, (r) => r.promptTokens + r.completionTokens), cost_usd: sum(rows, (r) => r.cost) });
const byCost = (a: Totals, b: Totals): number => b.cost_usd - a.cost_usd;

export function percentile(values: number[], share: number): number | null {
  if (!values.length) return null;
  const sorted = [...values].sort((a, b) => a - b);
  return sorted[Math.min(sorted.length - 1, Math.floor(share * sorted.length))];
}

/** The last `days` calendar days, today included. */
export function lastDays(rows: Row[], days: number, now: Date): Row[] {
  const first = new Date(now.getTime() - (days - 1) * DAY).toISOString().slice(0, 10);
  return rows.filter((r) => day(r) >= first);
}

export function overview(rows: Row[], days: number, now: Date, names: Names): AnalyticsResponse {
  const recent = lastDays(rows, days, now);
  const latencies = recent.map((r) => r.latency);
  const month = lastDays(rows, now.getUTCDate(), now);
  const daysInMonth = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth() + 1, 0)).getUTCDate();
  const count = (outcome: Row["outcome"], of = recent): number => of.filter((r) => r.outcome === outcome).length;
  const all = totals(recent);
  const dates = groupBy(recent, day);
  return {
    overview: {
      period_days: days, total_requests: all.requests, total_tokens: all.tokens, total_cost_usd: all.cost_usd,
      successful_requests: count("ok") + count("flagged"), failed_requests: count("failed") + count("refused"),
      policy_blocked_requests: count("refused"), policy_flagged_requests: count("flagged"),
      avg_latency_ms: mean(recent, (r) => r.latency), avg_ttft_ms: mean(recent, (r) => r.latency * 0.3),
      p50_latency_ms: percentile(latencies, 0.5), p95_latency_ms: percentile(latencies, 0.95), p99_latency_ms: percentile(latencies, 0.99),
      projected_month_end_cost_usd: (sum(month, (r) => r.cost) / now.getUTCDate()) * daysInMonth, forecast_basis_days: now.getUTCDate(),
    },
    by_model: [...groupBy(recent, (r) => r.model)].map(([model, of]) => ({ model, provider: of[0].provider, ...totals(of) })).sort(byCost),
    by_user: [...groupBy(recent, (r) => r.userId)]
      .map(([id, of]) => ({ user_id: id, email: names.users.get(id) ?? id, ...totals(of), blocked: count("refused", of), failed: count("failed", of), last_request_at: of[0].at.toISOString() }))
      .sort(byCost),
    by_team: [...groupBy(recent, (r) => r.teamId)].map(([id, of]) => ({ team_id: id, name: names.teams.get(id) ?? id, ...totals(of) })).sort(byCost),
    by_key: [...groupBy(recent, (r) => r.keyId)]
      .map(([id, of]) => ({ api_key_id: id, name: names.keys.get(id)?.name ?? null, key_prefix: names.keys.get(id)?.key_prefix ?? id, ...totals(of) }))
      .sort(byCost),
    daily_trend: Array.from({ length: days }, (_, i) => {
      const date = new Date(now.getTime() - (days - 1 - i) * DAY).toISOString().slice(0, 10);
      const of = dates.get(date) ?? [];
      return { date, ...totals(of), avg_latency_ms: mean(of, (r) => r.latency) };
    }),
    generated_at: now.toISOString(),
  };
}

export function cacheReport(rows: Row[], days: number, now: Date): CacheAnalyticsResponse {
  const looked = lastDays(rows, days, now).filter((r) => r.outcome !== "refused");
  const hits = looked.filter((r) => r.cache !== "miss");
  return {
    period_days: days, exact_hits: hits.filter((r) => r.cache === "exact").length, semantic_hits: hits.filter((r) => r.cache === "semantic").length,
    misses: looked.length - hits.length, hit_rate: looked.length ? hits.length / looked.length : 0,
    estimated_savings_usd: sum(hits, (r) => costOf(r.model, r.promptTokens, r.completionTokens)),
  };
}

export function policyReport(rows: Row[], days: number, now: Date): PolicyAnalyticsResponse {
  const events = lastDays(rows, days, now).filter((r) => r.reason);
  const action = (r: Row): string => (r.outcome === "refused" ? "block" : "flag");
  return {
    total_policy_events: events.length,
    by_action: [...groupBy(events, action)].map(([name, of]) => ({ action: name, count: of.length })),
    by_reason: [...groupBy(events, (r) => `${r.reason} ${action(r)}`)]
      .map(([, of]) => ({ reason_code: of[0].reason!, action: action(of[0]), count: of.length }))
      .sort((a, b) => b.count - a.count),
  };
}

type Condition = { column: string; op: string; value: unknown };
export type QuerySpec = { view: string; select: Array<string | { agg: string; column?: string }>; group_by?: string[]; where?: Condition[]; limit: number };
export type Line = Record<string, string | number | null>;

function holds(line: Line, { column, op, value }: Condition): boolean {
  const actual = line[column];
  if (op === "in") return (value as unknown[]).includes(actual);
  if (op === "=") return actual === value;
  if (op === "!=") return actual !== value;
  if (actual === null) return false;
  const wanted = value as string | number;
  if (op === ">") return actual > wanted;
  if (op === ">=") return actual >= wanted;
  if (op === "<") return actual < wanted;
  return actual <= wanted;
}

function aggregate(lines: Line[], agg: string, column?: string): number | null {
  if (agg === "count") return column ? lines.filter((l) => l[column] !== null).length : lines.length;
  const values = lines.map((l) => l[column!]).filter((v): v is number => typeof v === "number");
  if (!values.length) return null;
  const total = values.reduce((a, b) => a + b, 0);
  if (agg === "sum") return total;
  if (agg === "avg") return total / values.length;
  if (agg === "min") return Math.min(...values);
  if (agg === "max") return Math.max(...values);
  return percentile(values, agg === "p50" ? 0.5 : 0.95);
}

/** The query screen, over the same rows as everything else. */
export function runQuery(lines: Line[], spec: QuerySpec): { columns: string[]; rows: unknown[][]; row_count: number; truncated: boolean } {
  const kept = lines.filter((line) => (spec.where ?? []).every((condition) => holds(line, condition)));
  const group = spec.group_by?.[0];
  const groups = new Map<unknown, Line[]>();
  for (const line of kept) {
    const key = group ? line[group] : null;
    const of = groups.get(key);
    if (of) of.push(line);
    else groups.set(key, [line]);
  }
  const columns = spec.select.map((s) => (typeof s === "string" ? s : s.column ? `${s.agg}_${s.column}` : s.agg));
  const rows = [...groups].map(([key, of]) => spec.select.map((s) => (typeof s === "string" ? key : aggregate(of, s.agg, s.column))));
  return { columns, rows: rows.slice(0, spec.limit), row_count: Math.min(rows.length, spec.limit), truncated: rows.length > spec.limit };
}
