import { AGENTS, type Agent, type AgentsSummary } from "../../../sample-data/observability";
import { newId } from "../../../sample-data/useSample";
import { formatCost, formatNumber } from "../../../lib/utils";
import { defineScreen } from "../define";
import { downloadCsv } from "../downloadCsv";
import { chip, type Cell } from "../types";

const STATE: Record<Agent["state"], Cell> = { healthy: chip("Healthy", "ok"), under_review: chip("Under review", "warn"), new: chip("New", "soft"), paused: chip("Paused", "warn") };
const servers = (count: number) => (count === 0 ? "None" : `${count} ${count === 1 ? "server" : "servers"}`);

const exportAgents = (data: AgentsSummary) =>
  downloadCsv("agents.csv", [["Agent", "Owner", "Purpose", "Privileges", "Actions today", "State"], ...data.agents.map((a) => [a.name, a.owner, a.purpose, a.privileges, String(a.actions_today), a.state])]);

export const agents = defineScreen("agents", AGENTS, (data, update) => ({
  title: "Agents",
  description: "What each agent is for, what it may do, and what it did.",
  actions: [
    { label: "Export", run: () => exportAgents(data) },
    {
      label: "Register agent",
      primary: true,
      form: {
        title: "Register agent",
        fields: [{ name: "name", label: "Agent" }, { name: "owner", label: "Owner" }, { name: "purpose", label: "Purpose" }, { name: "privileges", label: "Privileges" }],
        submit: (v) => update((now) => ({ ...now, agents: [...now.agents, { id: newId("agent"), name: v.name, owner: v.owner, purpose: v.purpose, privileges: v.privileges, tool_servers: 0, actions_today: 0, state: "new" }] })),
      },
    },
  ],
  blocks: [
    {
      kind: "stats",
      stats: [
        { label: "Agents", value: String(data.agents.length), note: `${data.agents.filter((a) => a.owner).length} with an owner` },
        { label: "Actions today", value: formatNumber(data.actions_today), note: "Tool and API calls" },
        { label: "Waiting for approval", value: String(data.waiting_approval), note: "Human sign-off needed" },
        { label: "Loops stopped", value: String(data.loops_stopped), note: `Saved about ${formatCost(data.saved_usd)}` },
      ],
    },
    {
      kind: "table",
      noun: "agents",
      head: ["Agent", "Owner", "Purpose", "Privileges", "Tools", "Today", "State"],
      rows: data.agents.map((a) => [a.name, a.owner, a.purpose, a.privileges, servers(a.tool_servers), formatNumber(a.actions_today), STATE[a.state]]),
    },
  ],
}));
