export interface Agent {
  id: string;
  name: string;
  owner: string;
  purpose: string;
  privileges: string;
  tool_servers: number;
  actions_today: number;
  state: "healthy" | "under_review" | "new" | "paused";
}

export interface AgentsSummary {
  agents: Agent[];
  actions_today: number;
  waiting_approval: number;
  loops_stopped: number;
  saved_usd: number;
}

export const AGENTS: AgentsSummary = {
  agents: [
    { id: "support-bot", name: "support-bot", owner: "Maya Singh", purpose: "Answer tickets", privileges: "Read claims", tool_servers: 2, actions_today: 940, state: "under_review" },
    { id: "claims-triage", name: "claims-triage", owner: "Nina Costa", purpose: "Sort new claims", privileges: "Read, tag", tool_servers: 1, actions_today: 212, state: "healthy" },
    { id: "risk-reporter", name: "risk-reporter", owner: "Louis Gagnon", purpose: "Weekly report", privileges: "Read risk data", tool_servers: 1, actions_today: 46, state: "healthy" },
    { id: "campaign-writer", name: "campaign-writer", owner: "Alex Tremblay", purpose: "Draft campaigns", privileges: "No data access", tool_servers: 0, actions_today: 8, state: "healthy" },
  ],
  actions_today: 1206,
  waiting_approval: 2,
  loops_stopped: 1,
  saved_usd: 14,
};
