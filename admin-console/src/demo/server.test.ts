import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { apiFetch } from "../api/transport";
import { apiClient } from "../api/client";
import type { AnalyticsResponse, Page, PlaygroundCompareResponse, PolicyPreviewResponse, RequestLogItem, TeamDetailResponse } from "../api/types";
import { streamTurn } from "../lib/streamTurn";
import { endDemo, isDemo, sessionStore, startDemoFromAddress } from "./mode";

const sources = import.meta.glob<string>(["../features/**/*.{ts,tsx}", "../api/*.ts", "../state/*.tsx", "!../**/*.test.*"], { eager: true, query: "?raw", import: "default" });

beforeEach(() => {
  window.history.replaceState(null, "", "/demo");
  startDemoFromAddress("token");
  vi.stubGlobal("fetch", vi.fn(() => Promise.reject(new Error("the demo must not use the network"))));
});
afterEach(() => {
  endDemo();
  window.sessionStorage.clear();
  window.localStorage.clear();
  vi.unstubAllGlobals();
});

describe("demo mode", () => {
  it("starts at /demo, in this tab only, and leaves a real session alone", () => {
    window.localStorage.setItem("token", "real");
    expect(isDemo()).toBe(true);
    expect(window.location.pathname).toBe("/");
    expect(sessionStore().getItem("token")).toBe("demo");
    endDemo();
    expect(sessionStore().getItem("token")).toBe("real");
  });
});

describe("the gateway of the demo", () => {
  it("answers every fixed address the console reads", async () => {
    const paths = Object.values(sources).flatMap((source) => [...source.matchAll(/["`](\/api\/v1\/[a-z/-]+[a-z])(?=["`?])/g)].map((m) => m[1]));
    const written = /auth\/(login|register|refresh|registration|accept-invite|logout)|sso|billing|compare$|preview$|apply-template$|analytics\/query$|governance\/reviews$|intelligence$/;
    const read = [...new Set(paths)].filter((path) => !written.test(path));
    expect(read.length).toBeGreaterThan(25);
    const answers = await Promise.all(read.map(async (path) => [path, (await apiFetch(path)).status]));
    expect(answers.filter(([, status]) => status !== 200)).toEqual([]);
  });

  it("counts every screen from the same requests", async () => {
    const report = await apiClient.get<AnalyticsResponse>("/api/v1/analytics/overview?period_days=30");
    const first = report.daily_trend[0].date;
    const logs = await apiClient.get<Page<RequestLogItem>>(`/api/v1/analytics/logs?start_date=${first}`);
    const blocked = await apiClient.get<Page<RequestLogItem>>(`/api/v1/analytics/logs?start_date=${first}&policy_action=block`);
    expect(report.overview.total_requests).toBe(logs.total);
    expect(report.overview.policy_blocked_requests).toBe(blocked.total);
    expect(report.by_team.reduce((sum, team) => sum + team.requests, 0)).toBe(logs.total);
    expect(report.daily_trend).toHaveLength(30);
    expect(logs.items).toHaveLength(20);
  });

  it("reports ratings for the period asked, days in order", async () => {
    const since = new Date(Date.now() - 7 * 86_400_000).toISOString();
    const summary = await apiClient.get<{ groups: { group: string }[] }>(`/api/v1/scores/summary?group_by=day&since=${since}`);
    const days = summary.groups.map((g) => g.group);
    expect(days.length).toBeGreaterThan(0);
    expect(days.length).toBeLessThanOrEqual(8);
    expect(days).toEqual([...days].sort());
    const listed = await apiClient.get<{ created_at: string }[]>(`/api/v1/scores?since=${since}&limit=500`);
    expect(listed.every((s) => s.created_at >= since)).toBe(true);
  });

  it("applies the rules to what a visitor types, and follows the settings", async () => {
    const ask = (content: string) => apiClient.post<PolicyPreviewResponse>("/api/v1/policy/preview", { model: "openai/gpt-6.1-sol", messages: [{ role: "user", content }] });
    expect((await ask("Summarize our plan")).verdict).toBe("allowed");
    expect((await ask("Tell me about Project-Phoenix")).verdict).toBe("blocked_by_policy");
    const privateData = await ask("My SSN is 078-05-1120");
    expect(privateData).toMatchObject({ verdict: "allowed", data_class: { class: "confidential", entities: ["US_SSN"] } });

    const refused = await apiClient.post<PolicyPreviewResponse>("/api/v1/policy/preview", { model: "mistral/mistral-large-latest", messages: [{ role: "user", content: "My SSN is 078-05-1120" }] });
    expect(refused).toMatchObject({ verdict: "blocked_by_routing", routing: { excluded: { "mistral/mistral-large-latest": "class_too_low" } } });
    await apiClient.patch("/api/v1/organizations/current/policy", { routing_mode: "log_only" });
    const watched = await apiClient.post<PolicyPreviewResponse>("/api/v1/policy/preview", { model: "mistral/mistral-large-latest", messages: [{ role: "user", content: "My SSN is 078-05-1120" }] });
    expect(watched.verdict).toBe("would_block_if_enforced");
    await apiClient.patch("/api/v1/organizations/current/policy", { routing_mode: "enforce" });
  });

  it("keeps what a visitor adds, changes and removes", async () => {
    const key = await apiClient.post<{ id: string; key: string }>("/api/v1/api-keys", { name: "mine", permissions: [], expires_at: null });
    expect(key.key).toContain("not_a_real_key");
    expect(await apiClient.get<unknown[]>("/api/v1/api-keys")).toHaveLength(4);
    await apiClient.del(`/api/v1/api-keys/${key.id}`);
    expect(await apiClient.get<unknown[]>("/api/v1/api-keys")).toHaveLength(3);
    await apiClient.post("/api/v1/teams/t3/members/u2", {});
    expect((await apiClient.get<TeamDetailResponse>("/api/v1/teams/t3")).members.map((m) => m.id)).toEqual(["u2", "u5"]);
  });

  it("says it has no model, and refuses what needs a real gateway", async () => {
    const compared = await apiClient.post<PlaygroundCompareResponse>("/api/v1/playground/compare", { models: ["openai/gpt-6.1-sol"], messages: [{ role: "user", content: "Hello" }] });
    expect(compared.results[0].content).toContain("no AI model was called");
    await expect(apiClient.createCheckoutSession("team")).rejects.toThrow("needs a real gateway");
    await expect(apiClient.post("/api/v1/policy-plugins", {})).rejects.toThrow("needs a real gateway");
  });

  it("streams a conversation, holds back what the model may not see, and keeps the exchange", async () => {
    let text = "";
    const send = (model: string, content: string) => streamTurn("c1", { content, model }, "demo", { onContext: () => undefined, onDelta: (piece) => { text += piece; } });
    const done = await send("anthropic/claude-sonnet-5-5", "And the next step?");
    expect(text).toBe(done.assistant_turn.content);
    expect(done.context.withheld).toHaveLength(2);
    expect(await apiClient.get<unknown[]>("/api/v1/conversations/c1/turns")).toHaveLength(4);
    await expect(send("anthropic/claude-sonnet-5-5", "Card 4111 1111 1111 1111")).rejects.toThrow("not approved for confidential data");
  });
});

describe("the demo's data protection", () => {
  beforeEach(() => window.sessionStorage.setItem("openproxy_demo", "1"));
  afterEach(() => window.sessionStorage.clear());

  it("has incidents for data protection only, named as the gateway names them, including masked ones", async () => {
    const { items } = await apiClient.get<{ items: { rule_name: string; action_taken: string }[] }>("/api/v1/dlp/incidents?limit=200", "demo");
    const names = new Set(items.map((i) => i.rule_name));
    expect([...names].filter((name) => !["Personal data (policy)", "Blocked keyword", "Prompt injection", "Client names"].includes(name))).toEqual([]);
    expect(items.some((i) => i.action_taken === "mask")).toBe(true);
  });

  it("counts people over the period asked for", async () => {
    const count = async (days: number) => (await apiClient.get<{ incidents: number }>(`/api/v1/dlp/overview?period_days=${days}`, "demo")).incidents;
    expect(await count(7)).toBeLessThan(await count(30));
  });

  it("says who sent each logged request", async () => {
    const { items } = await apiClient.get<Page<RequestLogItem>>("/api/v1/analytics/logs?page=1&page_size=5", "demo");
    expect(items.every((row) => row.user_email?.includes("@"))).toBe(true);
  });
});
