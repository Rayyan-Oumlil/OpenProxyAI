export interface Agent {
  id: string;
  name: string;
  owner: string;
  purpose: string;
  privileges: string;
  tool_servers: number;
  actions_today: number;
  state: "healthy" | "new" | "paused";
  limits?: { short_lived_only?: boolean } & Record<string, unknown>;
}

export interface AgentsSummary {
  agents: Agent[];
  actions_today: number;
  waiting_approval: number;
  loops_stopped: number;
}

export interface Approval {
  id: string;
  agent: string;
  tool: string;
  preview: string;
  expires_at: string;
}
