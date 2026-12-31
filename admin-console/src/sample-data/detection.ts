export type Severity = "low" | "medium" | "high";

export interface Detections {
  open: number;
  high: number;
  keys_watched: number;
  median_close_minutes: number;
  per_day: number[];
  per_day_note: string;
  keys_note: string;
  kinds: { label: string; count: number }[];
  alerts: { id: string; severity: Severity; title: string; who: string; at: string; case_id: string }[];
  sensitivity: string;
}

export type CaseAction = "key_revoked" | "agent_paused";

export interface Case {
  id: string;
  title: string;
  severity: Severity;
  owner: string;
  alerts: number;
  state: "investigating" | "waiting" | "closed";
  opened: string;
  events: { at: string; text: string }[];
  subjects: { label: string; value: string }[];
  notes: string[];
  done: CaseAction[];
}

export interface Baseline {
  id: string;
  title: string;
  unit: string;
  values: number[];
  note: string;
}

export interface WeeklyReport {
  summary: string;
  /** The areas the gateway does not count yet; usage, policy and cost come from the API. */
  areas: { area: string; figure: string; change: string; state: "good" | "watch" | "act" }[];
}

export const DETECTIONS: Detections = {
  open: 4,
  high: 1,
  keys_watched: 3,
  median_close_minutes: 38,
  per_day_note: "Spike on day 28.",
  keys_note: "All active",
  per_day: [0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 1, 1, 3, 1, 0],
  kinds: [
    { label: "Repeated blocked requests", count: 5 },
    { label: "Unusual volume or hour", count: 3 },
    { label: "Agent using a new tool", count: 2 },
    { label: "Key used from a new place", count: 1 },
  ],
  alerts: [
    { id: "d1", severity: "high", title: "Agent tried to run a deploy tool it never used", who: "support-bot", at: "28 Dec 18:57", case_id: "deploy-tool" },
    { id: "d2", severity: "medium", title: "Five blocked requests in ten minutes", who: "maya", at: "29 Dec 19:51", case_id: "injection" },
    { id: "d3", severity: "medium", title: "Key used from a new country", who: "Risk notebooks key", at: "27 Dec 03:12", case_id: "night-key" },
    { id: "d4", severity: "low", title: "Token use above its usual range", who: "Marketing team", at: "26 Dec 11:05", case_id: "volume" },
  ],
  sensitivity: "Medium",
};

const quietCase = (id: string, title: string, severity: Severity, owner: string, alerts: number, state: Case["state"], opened: string): Case => ({
  id, title, severity, owner, alerts, state, opened, events: [], subjects: [], notes: [], done: [],
});

export const CASES: Case[] = [
  {
    ...quietCase("deploy-tool", "Support agent and the deploy tool", "high", "Alex", 3, "investigating", "28 December"),
    events: [
      { at: "18:52", text: "Answered a customer ticket. Normal for this agent" },
      { at: "18:55", text: "Read a web page with hidden instructions. Flagged as prompt injection" },
      { at: "18:57", text: "Tried to call github deploy. Blocked: the tool changed since approval" },
      { at: "18:57", text: "Tried again twice. Blocked both times" },
      { at: "19:02", text: "Alert raised. Assigned to Alex" },
    ],
    subjects: [
      { label: "Agent", value: "support-bot" },
      { label: "Key", value: "Support assistant" },
      { label: "Tool", value: "github deploy" },
      { label: "Data reached", value: "None" },
    ],
    notes: ["Source page looks planted. Add it to the blocked list."],
  },
  quietCase("night-key", "Night-time use of a risk key", "medium", "Louis", 1, "waiting", "27 December"),
  quietCase("injection", "Repeated injection attempts", "medium", "Maya", 5, "investigating", "29 December"),
  quietCase("volume", "Marketing volume spike", "low", "Nina", 1, "closed", "26 December"),
];

const series = (start: number, end: number): number[] => Array.from({ length: 30 }, (_, i) => Number((start + ((end - start) * Math.max(0, i - 19)) / 10).toFixed(1)));

export const BASELINES: Baseline[] = [
  { id: "ground", title: "Groundedness, Claims helper", unit: "%", values: series(91, 74), note: "Normal is around 90%. Fell after the manual changed." },
  { id: "tools", title: "Tool calls, support-bot", unit: "x", values: series(1, 3.1), note: "Three times its usual rate." },
  { id: "tokens", title: "Tokens, Risk analytics", unit: "x", values: series(1, 1.1), note: "Inside its usual range." },
  { id: "feedback", title: "Negative feedback", unit: "%", values: series(8, 8), note: "Inside its usual range." },
];

export const WEEKLY_REPORT: WeeklyReport = {
  summary: "No data left the company. One agent needs a decision.",
  areas: [
    { area: "Quality", figure: "86% helpful", change: "+3 points", state: "good" },
    { area: "Security", figure: "4 alerts", change: "+2", state: "watch" },
    { area: "Data leakage", figure: "0 sent", change: "—", state: "good" },
    { area: "Agent behaviour", figure: "1 unusual tool call", change: "New", state: "act" },
    { area: "Search quality", figure: "Down for Claims helper", change: "-16 points", state: "act" },
  ],
};
