import { toast } from "sonner";

import { FACTORY, RELEASE_CHECK, type Assistant, type Factory, type KnowledgeSource } from "../../../sample-data/factory";
import { newId, type Update } from "../../../sample-data/useSample";
import { formatCost, formatNumber, formatPercent } from "../../../lib/utils";
import { defineScreen } from "../define";
import { chip, type Block, type Cell } from "../types";

const KEY = "factory";
const PATH = ["Describe it", "Choose knowledge", "Instructions", "Test", "Publish"];
const STATUS: Record<Assistant["status"], { text: string; tone: "ok" | "warn" }> = { live: { text: "Live", tone: "ok" }, draft: { text: "Draft", tone: "warn" }, paused: { text: "Paused", tone: "warn" } };
const SOURCE_STATE: Record<KnowledgeSource["state"], Cell> = { ready: chip("Ready", "ok"), held: chip("Held by DLP", "err"), new: chip("New", "soft") };
/** The assistant the builder, publish and live screens are about. */
const CURRENT = "claims";

/** The five steps of making an assistant, with the ones before `current` done. */
const steps = (current: number): Block => ({ kind: "steps", steps: PATH.map((label, i) => ({ label, done: i < current, current: i === current })) });

const currentName = (data: Factory) => data.assistants.find((a) => a.id === CURRENT)?.name ?? "Assistant";

const setStatus = (update: Update<Factory>, status: Assistant["status"]) =>
  update((now) => ({ ...now, assistants: now.assistants.map((a) => (a.id === CURRENT ? { ...a, status } : a)) }));

const editable = (data: Factory, update: Update<Factory>, key: "draft" | "config") =>
  data[key].map((field) => ({
    ...field,
    onChange: (value: string) => update((now) => ({ ...now, [key]: now[key].map((f) => (f.label === field.label ? { ...f, value } : f)) })),
  }));

export const assistants = defineScreen(KEY, FACTORY, (data) => ({
  title: "Assistants",
  description: "Teams build their own assistants on company documents.",
  actions: [{ label: "Knowledge sources", to: "/knowledge-sources" }, { label: "New assistant", primary: true, to: "/assistants/new" }],
  blocks: [
    {
      kind: "cards",
      cards: data.assistants.map((a) => ({
        title: a.name,
        chip: STATUS[a.status],
        lines: [a.summary, a.note],
        actions: [{ label: "Open", to: a.status === "draft" ? "/assistants/builder" : "/assistants/live" }],
      })),
    },
    { kind: "text", title: "Every assistant goes through the gateway", lines: ["Same rules, same budgets and the same logs as everything else. People only get answers from documents they are allowed to read."] },
  ],
}));

export const newAssistant = defineScreen(KEY, FACTORY, (data, update) => ({
  title: "New assistant",
  description: "Answer a few questions. The security setup comes with the template.",
  actions: [{ label: "Cancel", to: "/p/ai_factory" }, { label: "Next: choose knowledge", primary: true, to: "/knowledge-sources" }],
  blocks: [
    steps(0),
    {
      kind: "cards",
      title: "Start from a template",
      cards: data.templates.map((t) => ({ title: t.name, lines: [t.line], choice: { selected: data.template === t.name, onSelect: () => update((now) => ({ ...now, template: t.name })) } })),
    },
    { kind: "fields", title: "About it", fields: editable(data, update, "draft") },
  ],
}));

export const knowledgeSources = defineScreen(KEY, FACTORY, (data, update) => ({
  title: "Knowledge sources",
  description: "The documents assistants are allowed to read.",
  actions: [
    {
      label: "Add source",
      primary: true,
      form: {
        title: "Add source",
        fields: [{ name: "name", label: "Source" }, { name: "read_by", label: "Read by" }],
        submit: (v) => update((now) => ({ ...now, sources: [...now.sources, { id: newId("source"), name: v.name, documents: null, read_by: v.read_by || "Nobody", last_synced: "Not synced", state: "new" }] })),
      },
    },
  ],
  blocks: [
    {
      kind: "table",
      noun: "sources",
      head: ["Source", "Documents", "Read by", "Last synced", "State"],
      rows: data.sources.map((s) => [s.name, s.documents === null ? "—" : formatNumber(s.documents), s.read_by, s.last_synced, SOURCE_STATE[s.state]]),
    },
    { kind: "text", lines: ["Omni DLP holds a drive that is open to the whole company until someone restricts it."] },
  ],
}));

const versions = (data: Factory): Block[] => (data.show_versions ? [{ kind: "facts", title: "Version history", facts: data.versions.map((v) => [v.version, v.note]) }] : []);

export const builder = defineScreen(KEY, FACTORY, (data, update) => ({
  title: currentName(data),
  description: "Set what it knows, how it behaves and who can use it.",
  actions: [
    { label: "Version history", run: () => update((now) => ({ ...now, show_versions: !now.show_versions })) },
    { label: "Run release check", primary: true, to: "/assistants/release-check" },
  ],
  blocks: [
    {
      kind: "columns",
      columns: [
        [{ kind: "fields", title: "Setup", fields: editable(data, update, "config") }],
        [{ kind: "facts", title: "Try it", facts: [["Question", data.trial.question], ["Answer", data.trial.answer]] }, ...versions(data)],
      ],
    },
  ],
}));

export const releaseCheck = defineScreen("release-check", RELEASE_CHECK, (data) => ({
  title: `Release check: ${data.assistant}`,
  description: "Built from your documents, run before anyone else can use it.",
  actions: [{ label: "Back to builder", to: "/assistants/builder" }, { label: "Approve and publish", primary: true, to: "/assistants/publish" }],
  blocks: [
    steps(3),
    {
      kind: "stats",
      stats: [
        { label: "Quality", value: formatPercent(data.quality, 0), note: `Gate is ${formatPercent(data.gate, 0)}` },
        { label: "Security", value: `${data.leaks} leaks`, note: `${formatNumber(data.attacks_tried)} attacks tried` },
        { label: "Approval", value: data.approver, note: `Signed ${data.approved_on}` },
      ],
    },
    { kind: "columns", columns: data.groups.map((group) => [{ kind: "facts", title: group.title, facts: group.checks.map((c) => [c.label, chip(c.result, "ok")]) }]) },
  ],
}));

export const publish = defineScreen(KEY, FACTORY, (data, update) => ({
  title: `Publish: ${currentName(data)}`,
  description: "Pick where people will find it.",
  actions: [
    {
      label: "Publish",
      primary: true,
      to: "/assistants/live",
      run: () => {
        setStatus(update, "live");
        toast.success("Published.");
      },
    },
  ],
  blocks: [
    steps(4),
    {
      kind: "cards",
      cards: data.channels.map((c) => ({
        title: c.name,
        lines: [c.line],
        choice: { selected: c.selected, onSelect: () => update((now) => ({ ...now, channels: now.channels.map((x) => (x.name === c.name ? { ...x, selected: !x.selected } : x)) })) },
      })),
    },
    { kind: "text", lines: ["Each channel goes through the same gateway, so the same rules and budgets apply."] },
  ],
}));

export const liveAssistant = defineScreen(KEY, FACTORY, (data, update) => {
  const paused = data.assistants.find((a) => a.id === CURRENT)?.status === "paused";
  const { live } = data;
  return {
    title: `${currentName(data)}, ${paused ? "paused" : "live"}`,
    description: "Use, quality and security for this assistant.",
    actions: [{ label: "Edit", to: "/assistants/builder" }, { label: paused ? "Resume" : "Pause", run: () => setStatus(update, paused ? "live" : "paused") }],
    blocks: [
      {
        kind: "stats",
        stats: [
          { label: "Users", value: formatNumber(live.users) },
          { label: "Questions", value: formatNumber(live.questions), note: `${formatCost(live.spent_usd)} spent` },
          { label: "Helpful", value: formatPercent(live.helpful, 0), note: `${live.escalated} escalated to a person` },
          { label: "Blocked prompts", value: String(live.blocked), note: live.leaks === 0 ? "No leaks" : `${live.leaks} leaks` },
        ],
      },
      {
        kind: "columns",
        columns: [
          [{ kind: "chart", title: "Questions per day", values: live.per_day, note: live.per_day_note }],
          [{ kind: "facts", title: "Most repeated without a good answer", facts: live.unanswered.map((u) => [u.question, `${u.times} times`]) }],
        ],
      },
    ],
  };
});
