import { useMutation } from "@tanstack/react-query";

import { apiFetch } from "../../api/transport";
import { Chip } from "../../components/screen/Chip";
import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { StatStrip } from "../../components/screen/StatStrip";
import { useApi } from "../../components/screen/useApi";
import { PageHeader } from "../../components/ui/PageHeader";
import { formatNumber } from "../../lib/utils";
import { useAuth } from "../../state/AuthContext";

const PATH = "/api/v1/dependency-map";

type Part = { id: string; type: string; name: string; details: Record<string, string> };
type Graph = { nodes: Part[]; edges: { source: string; target: string; seen: string }[] };

const GROUPS: [type: string, title: string][] = [
  ["agent", "Agents"],
  ["assistant", "Assistants"],
  ["api_key", "API keys"],
  ["model", "Models"],
  ["provider", "Providers"],
  ["tool", "Tools"],
  ["mcp_server", "Tool servers"],
  ["document", "Documents"],
];

const described = (details: Record<string, string>) =>
  Object.entries(details)
    .filter(([key]) => key !== "registered")
    .map(([key, value]) => `${key.replaceAll("_", " ")}: ${value}`)
    .join(" · ");

function Parts({ graph }: { graph: Graph }) {
  const names = new Map(graph.nodes.map((n) => [n.id, n.name]));
  const listed = (ids: string[]) => ids.map((id) => names.get(id) ?? id).join(", ");
  return (
    <>
      {GROUPS.map(([type, title]) => {
        const parts = graph.nodes.filter((n) => n.type === type);
        if (!parts.length) return null;
        return (
          <Panel key={type} title={title}>
            <ul className="stack-form">
              {parts.map((part) => {
                const uses = graph.edges.filter((e) => e.source === part.id).map((e) => e.target);
                const usedBy = graph.edges.filter((e) => e.target === part.id).map((e) => e.source);
                return (
                  <li key={part.id} className="composer__row">
                    <strong>{part.name}</strong>
                    {part.details.registered === "no" ? <Chip tone="warn">Not in the model registry</Chip> : null}
                    {uses.length ? <span>Uses: {listed(uses)}</span> : null}
                    {usedBy.length ? <span>Used by: {listed(usedBy)}</span> : null}
                    <span className="trace-note">{described(part.details)}</span>
                  </li>
                );
              })}
            </ul>
          </Panel>
        );
      })}
    </>
  );
}

export function DependencyMapPage() {
  const { token } = useAuth();
  const map = useApi<Graph>(PATH);
  const download = useMutation({
    mutationFn: async () => {
      const response = await apiFetch(`${PATH}/bom`, { headers: { Authorization: `Bearer ${token}` } });
      if (!response.ok) throw new Error("Could not make the file");
      const url = URL.createObjectURL(await response.blob());
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `ai-bom-${new Date().toISOString().slice(0, 10)}.cdx.json`;
      anchor.click();
      URL.revokeObjectURL(url);
    },
  });
  const count = (graph: Graph, type: string) => formatNumber(graph.nodes.filter((n) => n.type === type).length);

  return (
    <section className="page-wrap">
      <PageHeader
        title="Dependency map"
        description="What your agents, assistants and keys depend on: set up by you, or seen in calls over the last 30 days."
        actions={
          <button type="button" className="btn-link btn-link--primary" disabled={download.isPending} onClick={() => download.mutate()}>
            Download AI BOM
          </button>
        }
      />
      {download.isError ? <p role="alert">{download.error.message}</p> : null}
      <Loaded query={map}>
        {(graph) =>
          graph.nodes.length === 0 ? (
            <p className="trace-note">Nothing to map yet. Send a request through the gateway, or register a model.</p>
          ) : (
            <>
              <StatStrip
                stats={[
                  { label: "Models", value: count(graph, "model") },
                  { label: "Agents", value: count(graph, "agent") },
                  { label: "Tool servers", value: count(graph, "mcp_server") },
                  { label: "Links", value: formatNumber(graph.edges.length) },
                ]}
              />
              <Parts graph={graph} />
            </>
          )
        }
      </Loaded>
    </section>
  );
}
