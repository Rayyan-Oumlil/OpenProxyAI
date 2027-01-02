import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Trash2 } from "lucide-react";
import { toast } from "sonner";

import { useConfirm } from "../../components/ui/ConfirmDialog";
import { DataTable, type Column } from "../../components/ui/DataTable";
import { PageHeader } from "../../components/ui/PageHeader";
import { StatusBadge, type Verdict } from "../../components/ui/StatusBadge";
import { useAuth } from "../../state/AuthContext";
import { AddConnectorDialog } from "./AddConnectorDialog";
import { ConnectorPanel } from "./ConnectorPanel";
import { connectorsApi } from "./api";
import type { Connector, ConnectorKind, CreateConnectorRequest, HealthStatus, NewVersionRequest, UpdateConnectorRequest } from "./types";

const KEY = ["connectors"];
const KIND: Record<ConnectorKind, string> = { openapi: "REST (OpenAPI)", soap: "SOAP", database: "PostgreSQL, read only" };
// "reachable" is not a success: the credential was not verified.
const HEALTH: Record<HealthStatus, { verdict: Verdict; label: string }> = {
  untested: { verdict: "neutral", label: "Not tested" },
  ok: { verdict: "allowed", label: "Checked OK" },
  reachable: { verdict: "pending", label: "Reachable, not verified" },
  failed: { verdict: "blocked", label: "Check failed" },
};

const message = (err: unknown): string => (err instanceof Error ? err.message : "Request failed");

export function ConnectorsPage() {
  const { token } = useAuth();
  const qc = useQueryClient();
  const confirm = useConfirm();
  const [showAdd, setShowAdd] = useState(false);
  const [openId, setOpenId] = useState<string | null>(null);

  const list = useQuery({ queryKey: KEY, queryFn: () => connectorsApi.list(token!), enabled: Boolean(token) });
  const templates = useQuery({ queryKey: ["connector-templates"], queryFn: () => connectorsApi.templates(token!), enabled: Boolean(token) });

  const onError = (err: unknown) => toast.error(message(err));
  const refresh = () => void qc.invalidateQueries({ queryKey: KEY });
  const create = useMutation({
    mutationFn: (data: CreateConnectorRequest) => connectorsApi.create(data, token!),
    onSuccess: (connector) => {
      toast.success(`${connector.name} added. Check the connection before relying on it.`);
      setShowAdd(false);
      setOpenId(connector.id);
      refresh();
    },
    onError,
  });
  const change = useMutation({ mutationFn: (run: () => Promise<unknown>) => run(), onSuccess: refresh, onError });
  const update = (id: string, data: UpdateConnectorRequest) => change.mutate(() => connectorsApi.update(id, data, token!));

  async function remove(connector: Connector) {
    const ok = await confirm({
      title: `Remove ${connector.name}?`,
      description: "Its versions and stored credential are deleted. Agents lose access to its tools.",
      confirmLabel: "Remove connector",
      destructive: true,
    });
    if (ok) change.mutate(() => connectorsApi.remove(connector.id, token!));
  }

  const columns: Column<Connector>[] = [
    {
      key: "name",
      header: "Connector",
      cell: (c) => (
        <div>
          <div className="dt__mono">{c.name}</div>
          <div className="mcp-tool-desc">{c.base_url}</div>
          {c.template ? <StatusBadge verdict="pending">Template, not tried on a real system</StatusBadge> : null}
        </div>
      ),
    },
    { key: "kind", header: "Type", cell: (c) => KIND[c.kind] },
    { key: "tools", header: "Tools on", cell: (c) => `${c.tools.filter((t) => t.enabled).length} of ${c.tools.length}` },
    {
      key: "health",
      header: "Connection",
      cell: (c) => <StatusBadge verdict={HEALTH[c.health_status].verdict}>{HEALTH[c.health_status].label}</StatusBadge>,
    },
    {
      key: "status",
      header: "Status",
      cell: (c) => <StatusBadge verdict={c.is_active ? "allowed" : "neutral"}>{c.is_active ? "Active" : "Disabled"}</StatusBadge>,
    },
    {
      key: "actions",
      header: "Actions",
      cell: (c) => (
        <div className="mcp-actions" onClick={(e) => e.stopPropagation()}>
          <button type="button" className="btn-outline" disabled={change.isPending} onClick={() => change.mutate(() => connectorsApi.check(c.id, token!))} aria-label={`Check ${c.name}`}>
            Check
          </button>
          <button type="button" className="btn-outline" disabled={change.isPending} onClick={() => update(c.id, { is_active: !c.is_active })}>
            {c.is_active ? "Disable" : "Enable"}
          </button>
          <button type="button" className="btn-icon-only" aria-label={`Remove ${c.name}`} disabled={change.isPending} onClick={() => void remove(c)}>
            <Trash2 size={15} className="text-accent-rose" aria-hidden />
          </button>
        </div>
      ),
    },
  ];

  return (
    <section className="page-wrap">
      <PageHeader
        title="Connectors"
        description="Business systems your agents use as tools through /v1/mcp, under the same policy, grants and audit log as MCP servers."
        actions={
          <button type="button" className="bg-accent-sky" onClick={() => setShowAdd(true)}>
            <Plus size={15} aria-hidden /> Add connector
          </button>
        }
      />
      <DataTable
        caption="Connectors"
        columns={columns}
        rows={list.data}
        getRowId={(c) => c.id}
        isLoading={list.isLoading}
        error={list.isError ? { title: "Unable to load connectors", detail: message(list.error), onRetry: () => void list.refetch() } : null}
        empty={{ title: "No connectors", detail: "Import an OpenAPI or WSDL file, or connect a database." }}
        onRowClick={(c) => setOpenId((current) => (current === c.id ? null : c.id))}
        expandedId={openId}
        renderExpanded={(c) => (
          <ConnectorPanel
            connector={c}
            busy={change.isPending}
            onUpdate={(data) => update(c.id, data)}
            onNewVersion={(data: NewVersionRequest) => change.mutate(() => connectorsApi.addVersion(c.id, data, token!))}
            onActivate={(version) => change.mutate(() => connectorsApi.activate(c.id, version, token!))}
          />
        )}
        getRowLabel={(c) => c.name}
      />
      {showAdd ? (
        <AddConnectorDialog
          open
          templates={templates.data ?? []}
          onClose={() => setShowAdd(false)}
          onSave={(data) => create.mutate(data)}
          isSaving={create.isPending}
        />
      ) : null}
    </section>
  );
}
