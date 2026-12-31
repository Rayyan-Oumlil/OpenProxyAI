import { BASELINES, CASES, DETECTIONS, type Case, type CaseAction, type Severity } from "../../../sample-data/detection";
import { newId, type Update } from "../../../sample-data/useSample";
import { defineScreen } from "../define";
import { chip, link, type Cell, type ScreenAction, type ScreenSpec } from "../types";

const SEVERITY: Record<Severity, Cell> = { low: chip("Low"), medium: chip("Medium", "warn"), high: chip("High", "err") };
const STATE: Record<Case["state"], Cell> = { investigating: chip("Investigating", "soft"), waiting: chip("Waiting", "soft"), closed: chip("Closed") };
const casePath = (id: string) => `/cases/${id}`;

export const detectionAlerts = defineScreen("detections", DETECTIONS, (data, update) => ({
  title: "Alerts",
  description: "Unusual behaviour by people, keys and agents.",
  actions: [
    { label: "Detection settings", form: { title: "Detection settings", fields: [{ name: "sensitivity", label: "Sensitivity", options: ["Medium", "Low", "High"] }], submit: (v) => update((now) => ({ ...now, sensitivity: v.sensitivity })) } },
    { label: "Open cases", primary: true, to: "/cases" },
  ],
  blocks: [
    {
      kind: "stats",
      stats: [
        { label: "Open alerts", value: String(data.open), note: `${data.high} high` },
        { label: "Keys being watched", value: String(data.keys_watched), note: data.keys_note },
        { label: "Median time to close", value: `${data.median_close_minutes} min`, note: "Last 30 days" },
        { label: "Sensitivity", value: data.sensitivity },
      ],
    },
    {
      kind: "columns",
      columns: [
        [{ kind: "chart", title: "Alerts per day", values: data.per_day, note: data.per_day_note }],
        [{ kind: "facts", title: "Kinds of behaviour", facts: data.kinds.map((k) => [k.label, String(k.count)]) }],
      ],
    },
    { kind: "table", noun: "alerts", head: ["Severity", "Alert", "Who", "When"], rows: data.alerts.map((a) => [SEVERITY[a.severity], link(a.title, casePath(a.case_id)), a.who, a.at]) },
  ],
}));

function caseList(all: Case[], update: Update<Case[]>): ScreenSpec {
  return {
    title: "Cases",
    description: "Investigations your team is working on.",
    actions: [
      {
        label: "New case",
        primary: true,
        form: {
          title: "New case",
          fields: [{ name: "title", label: "Case" }, { name: "severity", label: "Severity", options: ["medium", "low", "high"] }, { name: "owner", label: "Owner" }],
          submit: (v) =>
            update((now) => [...now, { id: newId("case"), title: v.title, severity: v.severity as Severity, owner: v.owner, alerts: 0, state: "investigating", opened: "today", events: [], subjects: [], notes: [], done: [] }]),
        },
      },
    ],
    blocks: [
      {
        kind: "table",
        noun: "cases",
        head: ["Case", "Severity", "Owner", "Alerts", "State"],
        rows: all.map((c) => [link(c.title, casePath(c.id)), SEVERITY[c.severity], c.owner, String(c.alerts), STATE[c.state]]),
        links: all.map((c) => casePath(c.id)),
      },
    ],
  };
}

export const cases = defineScreen("cases", CASES, caseList);

const RESPONSES: { action: CaseAction; label: string; done: string; event: string }[] = [
  { action: "key_revoked", label: "Revoke the key", done: "Key revoked", event: "Key revoked." },
  { action: "agent_paused", label: "Pause the agent", done: "Agent paused", event: "Agent paused." },
];

function caseActions(open: Case, update: Update<Case[]>): ScreenAction[] {
  const change = (patch: (now: Case) => Case) => update((all) => all.map((c) => (c.id === open.id ? patch(c) : c)));
  const responses = RESPONSES.map(({ action, label, done, event }): ScreenAction => ({
    label: open.done.includes(action) ? done : label,
    run: () => change((c) => (c.done.includes(action) ? c : { ...c, done: [...c.done, action], events: [...c.events, { at: "Now", text: event }] })),
  }));
  const closed = open.state === "closed";
  return [...responses, { label: closed ? "Reopen case" : "Close case", primary: true, run: () => change((c) => ({ ...c, state: closed ? "investigating" : "closed" })) }];
}

export const caseDetail = defineScreen("cases", CASES, (all, update, params) => {
  const list = caseList(all, update);
  const open = all.find((c) => c.id === params.id);
  if (!open) return list;
  return {
    ...list,
    panel: {
      title: open.title,
      subtitle: `Case opened ${open.opened}. Owner: ${open.owner}. ${open.state === "closed" ? "Closed." : "Open."}`,
      closeTo: "/cases",
      actions: caseActions(open, update),
      blocks: [
        open.events.length
          ? { kind: "facts", title: "What happened", facts: open.events.map((e) => [e.at, e.text]) }
          : { kind: "text", title: "What happened", lines: ["Nothing recorded yet."] },
        ...(open.subjects.length ? [{ kind: "facts" as const, title: "Who and what", facts: open.subjects.map((s): [string, Cell] => [s.label, s.value]) }] : []),
        ...(open.notes.length ? [{ kind: "text" as const, title: "Notes", lines: open.notes }] : []),
      ],
    },
  };
});

export const baselines = defineScreen("baselines", BASELINES, (data) => ({
  title: "Baselines",
  description: "What is normal for each model, agent and team, and what drifted.",
  blocks: [0, 2].map((from) => ({
    kind: "columns",
    columns: data.slice(from, from + 2).map((b) => [{ kind: "chart", title: b.title, unit: b.unit, values: b.values, note: b.note }]),
  })),
}));
