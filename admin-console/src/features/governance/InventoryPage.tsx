import { useNavigate } from "react-router-dom";

import type { ApiKeyResponse, ModelRegistryEntry } from "../../api/types";
import { Chip } from "../../components/screen/Chip";
import { Panel } from "../../components/screen/Panel";
import { SearchTable } from "../../components/screen/SearchTable";
import { StatStrip } from "../../components/screen/StatStrip";
import { useApi } from "../../components/screen/useApi";
import type { Column } from "../../components/ui/DataTable";
import { PageHeader } from "../../components/ui/PageHeader";
import { formatNumber } from "../../lib/utils";
import { showSamples } from "../../samples";
import { DISCOVERY } from "../../sample-data/dlp";
import { useSample } from "../../sample-data/useSample";
import type { AgentsSummary } from "../agents/types";
import type { McpServer } from "../mcp/types";
import { agentAssets, connectorAssets, inventory, type Asset } from "./inventory";

const COLUMNS: Column<Asset>[] = [
  { key: "name", header: "Name", cell: (a) => a.name },
  { key: "kind", header: "Kind", cell: (a) => a.kind },
  { key: "detail", header: "Detail", cell: (a) => a.detail },
  { key: "owner", header: "Owner", cell: (a) => a.owner ?? "—" },
  { key: "risk", header: "Risk", cell: (a) => a.risk ?? "Not rated" },
  { key: "status", header: "Status", cell: (a) => <Chip tone={a.active ? "ok" : "neutral"}>{a.active ? "Active" : "Off"}</Chip> },
];

export function InventoryPage() {
  const navigate = useNavigate();
  const models = useApi<ModelRegistryEntry[]>("/api/v1/model-registry");
  const servers = useApi<McpServer[]>("/api/v1/mcp-servers");
  const keys = useApi<ApiKeyResponse[]>("/api/v1/api-keys");

  const agentList = useApi<AgentsSummary>("/api/v1/agents");
  const agents = agentList.data?.agents;
  // The same key as the Data discovery screen, so what is added there shows here.
  const [{ sources }] = useSample("data-discovery", DISCOVERY);
  const rows = [...inventory(models.data, servers.data, keys.data), ...agentAssets(agents ?? []), ...(showSamples() ? connectorAssets(sources) : [])];
  const missing = [
    ...(models.isError ? ["Models"] : []),
    ...(servers.isError ? ["Tool servers"] : []),
    ...(keys.isError ? ["Application keys"] : []),
    ...(agentList.isError ? ["Agents"] : []),
  ];
  const loading = models.isLoading || servers.isLoading || keys.isLoading || agentList.isLoading;
  const count = (list: unknown[] | undefined) => (list ? formatNumber(list.length) : "—");

  return (
    <section className="page-wrap">
      <PageHeader title="Inventory" description={showSamples() ? "Models, applications, agents, tool servers and data connectors." : "Models, applications, agents and tool servers."} />
      <StatStrip
        stats={[
          { label: "Models", value: count(models.data), to: "/model-registry" },
          { label: "Tool servers", value: count(servers.data), to: "/mcp-servers" },
          { label: "Application keys", value: count(keys.data), to: "/api-keys" },
          { label: "Agents", value: count(agents), to: "/agents" },
          ...(showSamples() ? [{ label: "Data connectors", value: count(sources), to: "/data-discovery" }] : []),
        ]}
      />
      {missing.map((part) => (
        <p key={part} className="trace-note" role="alert">
          {part} could not be loaded, so they are not listed.
        </p>
      ))}
      <Panel flush>
        <SearchTable
          caption="Inventory"
          noun="items"
          rows={loading ? undefined : rows}
          isLoading={loading}
          columns={COLUMNS}
          getRowId={(a) => a.id}
          searchText={(a) => `${a.name} ${a.kind} ${a.detail} ${a.owner ?? ""}`}
          onRowClick={(a) => navigate(a.to)}
          empty={{ title: "Nothing registered yet", detail: "Add a model, a tool server or an API key." }}
        />
      </Panel>
    </section>
  );
}
