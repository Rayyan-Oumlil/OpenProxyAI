import type { ApiKeyResponse, ModelRegistryEntry } from "../../api/types";
import type { DataSource } from "../../sample-data/dlp";
import type { Agent } from "../agents/types";
import type { McpServer } from "../mcp/types";

export interface Asset {
  id: string;
  name: string;
  kind: "Model" | "Tool server" | "Application key" | "Agent" | "Data connector";
  detail: string;
  owner: string | null;
  risk: string | null;
  active: boolean;
  to: string;
}

const capitalize = (word: string): string => word.charAt(0).toUpperCase() + word.slice(1);

/** One list of what the gateway knows about. Unknown owners and ratings stay empty rather than guessed. */
export function inventory(models: ModelRegistryEntry[] = [], servers: McpServer[] = [], keys: ApiKeyResponse[] = []): Asset[] {
  return [
    ...models.map((m): Asset => ({ id: `model:${m.id}`, name: m.model_id, kind: "Model", detail: m.provider, owner: m.owner, risk: capitalize(m.risk_rating), active: m.enabled, to: "/model-registry" })),
    ...servers.map((s): Asset => ({ id: `server:${s.id}`, name: s.name, kind: "Tool server", detail: s.url, owner: null, risk: null, active: s.is_active, to: "/mcp-servers" })),
    ...keys.map((k): Asset => ({ id: `key:${k.id}`, name: k.name ?? k.key_prefix, kind: "Application key", detail: `${k.key_prefix}…`, owner: null, risk: null, active: k.is_active, to: "/api-keys" })),
  ];
}

export function agentAssets(agents: Agent[]): Asset[] {
  return agents.map((a): Asset => ({ id: `agent:${a.id}`, name: a.name, kind: "Agent", detail: a.purpose, owner: a.owner || null, risk: null, active: a.state !== "paused", to: "/agents" }));
}

/** What has no registry yet. */
export function connectorAssets(sources: DataSource[]): Asset[] {
  return [
    ...sources.map((s): Asset => ({ id: `source:${s.id}`, name: s.name, kind: "Data connector", detail: s.kind, owner: null, risk: s.risk ? capitalize(s.risk) : null, active: true, to: "/data-discovery" })),
  ];
}
