import { ACCESS_RULES, AI_APPS, type AiApp, type Risk } from "../../../sample-data/governance";
import { newId } from "../../../sample-data/useSample";
import { defineScreen } from "../define";
import { chip, type Cell } from "../types";

const RISK: Record<Risk, Cell> = { low: chip("Low", "ok"), medium: chip("Medium", "warn"), high: chip("High", "err") };
const STATUS: Record<AiApp["status"], Cell> = { approved: chip("Approved", "ok"), not_approved: chip("Not approved", "err"), in_review: chip("In review", "warn") };
const RULE_ACTIONS = ["Allow", "Warn", "Ask for a reason", "Block", "Audit"];

const accounts = (app: AiApp) => (app.agents > 0 ? "Company" : app.personal_accounts === 0 ? "All company" : `${app.personal_accounts} personal`);

export const aiApps = defineScreen("ai-apps", AI_APPS, (data) => ({
  title: "AI apps",
  description: "Every AI service people use, approved or not.",
  actions: [{ label: "Set access rules", primary: true, to: "/access-rules" }],
  blocks: [
    {
      kind: "stats",
      stats: [
        { label: "AI apps found", value: String(data.apps_found), note: "Last 30 days" },
        { label: "Not approved", value: String(data.not_approved), note: "Shadow AI" },
        { label: "Personal accounts", value: String(data.personal_accounts), note: "Used for work" },
        { label: "People covered", value: `${data.people_covered} of ${data.people_total}`, note: "Browser extension installed" },
      ],
    },
    {
      kind: "table",
      noun: "apps",
      head: ["App", "Seen through", "People", "Accounts", "Risk", "Status"],
      rows: data.apps.map((app) => [app.name, app.seen_through, app.agents > 0 ? `${app.agents} agent` : String(app.people), accounts(app), RISK[app.risk], STATUS[app.status]]),
    },
  ],
}));

export const accessRules = defineScreen("access-rules", ACCESS_RULES, (data, update) => ({
  title: "Access rules",
  description: "What people may do with each AI service, on every channel.",
  actions: [
    {
      label: "New rule",
      primary: true,
      form: {
        title: "New rule",
        fields: [
          { name: "subject", label: "Service or group" },
          { name: "who", label: "Who" },
          { name: "action", label: "Action", options: RULE_ACTIONS },
          { name: "on_insist", label: "If they insist" },
        ],
        submit: (v) => update((now) => ({ ...now, rules: [...now.rules, { id: newId("rule"), subject: v.subject, who: v.who || "Everyone", action: v.action, on_insist: v.on_insist }] })),
      },
    },
  ],
  blocks: [
    { kind: "table", noun: "rules", head: ["Service or group", "Who", "Action", "If they insist"], rows: data.rules.map((r) => [r.subject, r.who, r.action, r.on_insist]) },
    { kind: "facts", title: "Repeated violations", facts: data.repeat_violations.map((v) => [v.after, v.then]) },
  ],
}));
