import { toast } from "sonner";

import { DISCOVERY, EMPLOYEE_NOTICES, PROTECTED_CONTENT, RAG_GUARD, type DataSource, type EmployeeNotice, type RagGuard } from "../../../sample-data/dlp";
import { newId } from "../../../sample-data/useSample";
import { formatNumber, formatPercent } from "../../../lib/utils";
import { defineScreen } from "../define";
import { chip, type Cell, type ScreenAction } from "../types";

const LEVEL: Record<EmployeeNotice["level"], { text: string; tone: "soft" | "warn" | "err" }> = {
  nudge: { text: "Nudge", tone: "soft" },
  warning: { text: "Warning", tone: "warn" },
  reason: { text: "Reason needed", tone: "warn" },
  blocked: { text: "Blocked", tone: "err" },
};
const EVENT: Record<RagGuard["events"][number]["action"], Cell> = {
  removed: chip("Removed", "warn"),
  quarantined: chip("Quarantined", "err"),
  throttled: chip("Throttled", "warn"),
  purged: chip("Purged", "ok"),
};
const RISK: Record<NonNullable<DataSource["risk"]>, Cell> = { low: chip("Low", "ok"), medium: chip("Medium", "warn"), high: chip("High", "err") };

const noticeAction = ({ label, outcome, to }: EmployeeNotice["actions"][number]): ScreenAction =>
  to ? { label, to } : { label, run: () => void toast.success(outcome) };

export const employeeView = defineScreen("employee-view", EMPLOYEE_NOTICES, (notices) => ({
  title: "What employees see",
  description: "Four ways the browser extension speaks to someone, from gentlest to firmest.",
  actions: [{ label: "Edit the rules", to: "/rules" }],
  blocks: [{ kind: "cards", cards: notices.map((n) => ({ title: n.title, chip: LEVEL[n.level], lines: n.lines, actions: n.actions.map(noticeAction) })) }],
}));

export const protectedContent = defineScreen("protected-content", PROTECTED_CONTENT, (data, update) => ({
  title: "Protected content",
  description: "Catch confidential material even when it is reworded.",
  actions: [
    {
      label: "Add documents",
      primary: true,
      form: {
        title: "Add documents",
        fields: [
          { name: "name", label: "Collection" },
          { name: "documents", label: "Number of documents" },
          { name: "action", label: "Action", options: ["Block", "Warn", "Escalate"] },
        ],
        submit: (v) => {
          const count = Number(v.documents) || 0;
          update((now) => ({ ...now, documents: now.documents + count, collections: [...now.collections, { id: newId("set"), name: v.name, documents: count, action: v.action }] }));
        },
      },
    },
  ],
  blocks: [
    {
      kind: "stats",
      stats: [
        { label: "Documents protected", value: formatNumber(data.documents), note: "Stored as fingerprints, not text" },
        { label: "Paraphrase matches", value: String(data.paraphrase_matches), note: "Last 30 days" },
        { label: "Closest match today", value: formatPercent(data.closest_match, 0), note: `Above the ${formatPercent(data.threshold, 0)} line` },
      ],
    },
    {
      kind: "columns",
      columns: [
        [
          {
            kind: "facts",
            title: "Caught by meaning",
            facts: [
              ["What was typed", data.example.typed],
              ["Restricted document it resembles", data.example.resembles],
              ["Similarity", formatPercent(data.example.similarity, 0)],
              ["Identifiers found", data.example.identifiers],
              ["Result", chip(data.example.action, "err")],
            ],
          },
        ],
        [{ kind: "table", title: "What is protected", noun: "collections", head: ["Collection", "Documents", "Action"], rows: data.collections.map((c) => [c.name, formatNumber(c.documents), c.action]) }],
      ],
    },
  ],
}));

export const ragProtection = defineScreen("rag-protection", RAG_GUARD, (data) => ({
  title: "RAG protection",
  description: "Guard what goes into search indexes and what comes out.",
  actions: [{ label: "View sources", to: "/knowledge-sources" }],
  blocks: [
    { kind: "steps", steps: data.stages.map((s) => ({ label: s.label, done: s.done, current: !s.done })) },
    {
      kind: "stats",
      stats: [
        { label: "Chunks labelled", value: formatNumber(data.chunks_labelled), note: "Owner, class, team, region, access" },
        { label: "Hidden instructions found", value: String(data.hidden_instructions), note: "Removed before the model read them" },
        { label: "Retrievals refused", value: String(data.retrievals_refused), note: "Reader had no access" },
      ],
    },
    { kind: "table", title: "Recent events", noun: "events", head: ["What happened", "Source", "Person", "Action"], rows: data.events.map((e) => [e.what, e.source, e.person ?? "—", EVENT[e.action]]) },
  ],
}));

export const dataDiscovery = defineScreen("data-discovery", DISCOVERY, (data, update) => ({
  title: "Data discovery",
  description: "Find sensitive data already sitting where AI can reach it.",
  actions: [
    {
      label: "Add source",
      form: {
        title: "Add source",
        fields: [
          { name: "name", label: "Source" },
          { name: "kind", label: "Kind", options: ["File share", "Help desk", "Wiki", "Storage"] },
          { name: "readers", label: "Who can read" },
        ],
        submit: (v) => update((now) => ({ ...now, sources: [...now.sources, { id: newId("source"), name: v.name, kind: v.kind, sensitive_files: null, readers: v.readers || "—", risk: null }] })),
      },
    },
    {
      label: "Scan now",
      primary: true,
      run: () => {
        update((now) => ({ ...now, last_scan: "Just now" }));
        toast.success("Scan finished.");
      },
    },
  ],
  blocks: [
    {
      kind: "stats",
      stats: [
        { label: "Files scanned", value: formatNumber(data.files_scanned), note: `Last scan: ${data.last_scan}` },
        { label: "With sensitive data", value: formatNumber(data.sensitive_files), note: `${formatPercent(data.sensitive_files / data.files_scanned, 1)} of files` },
        { label: "Open to everyone", value: String(data.open_to_everyone), note: "Fix these first" },
      ],
    },
    {
      kind: "table",
      title: "Sources",
      noun: "sources",
      head: ["Source", "Kind", "Sensitive files", "Who can read", "Risk"],
      rows: data.sources.map((s) => [s.name, s.kind, s.sensitive_files === null ? "Not scanned" : String(s.sensitive_files), s.readers, s.risk ? RISK[s.risk] : "—"]),
    },
    { kind: "text", title: "Suggested next step", lines: [data.suggestion] },
  ],
}));
