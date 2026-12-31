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

export interface AlertRule {
  id: string;
  name: string;
  condition: string;
  channel: string;
  state: "firing" | "quiet" | "new";
}

export interface AlertRules {
  headline: string;
  rules: AlertRule[];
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

export const ALERT_RULES: AlertRules = {
  headline: "1 alert is firing. mistral error rate has been above 10% for 40 minutes.",
  rules: [
    { id: "a1", name: "Provider errors", condition: "Error rate above 10% for 5 minutes", channel: "#ai-ops", state: "firing" },
    { id: "a2", name: "Slow answers", condition: "95th percentile above 4 s", channel: "#ai-ops", state: "quiet" },
    { id: "a3", name: "Spend spike", condition: "Daily spend doubles", channel: "Admins by email", state: "quiet" },
    { id: "a4", name: "No traffic", condition: "No requests for 30 minutes on a weekday", channel: "On call", state: "quiet" },
  ],
};
