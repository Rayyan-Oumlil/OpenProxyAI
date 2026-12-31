import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { apiClient } from "../../api/client";
import { Chip } from "../../components/screen/Chip";
import { Panel } from "../../components/screen/Panel";
import { SearchTable } from "../../components/screen/SearchTable";
import { useApi } from "../../components/screen/useApi";
import { useConfirm } from "../../components/ui/ConfirmDialog";
import type { Column } from "../../components/ui/DataTable";
import { PageHeader } from "../../components/ui/PageHeader";
import { useAuth } from "../../state/AuthContext";
import { SsoConnectionForm } from "./SsoConnectionForm";

export interface SsoConnection {
  id: string;
  provider_name: string;
  protocol: string;
  domain_hint: string | null;
  is_active: boolean;
}

const PATH = "/api/v1/sso/connections";

export function CompanySignInPage() {
  const { token } = useAuth();
  const client = useQueryClient();
  const confirm = useConfirm();
  const query = useApi<SsoConnection[]>(PATH);
  const refresh = () => client.invalidateQueries({ queryKey: ["api", PATH] });

  const remove = useMutation({
    mutationFn: (id: string) => apiClient.del<void>(`${PATH}/${id}`, token!),
    onSuccess: refresh,
    onError: (error) => toast.error(error instanceof Error ? error.message : "Could not remove the connection"),
  });

  async function ask(connection: SsoConnection) {
    const ok = await confirm({
      title: "Remove this connection?",
      description: `People who sign in with ${connection.provider_name} will no longer be able to.`,
      confirmLabel: "Remove connection",
      destructive: true,
    });
    if (ok) remove.mutate(connection.id);
  }

  const columns: Column<SsoConnection>[] = [
    { key: "name", header: "Name", cell: (c) => c.provider_name },
    { key: "protocol", header: "Protocol", cell: (c) => (c.protocol === "saml" ? "SAML" : "OpenID Connect") },
    { key: "domain", header: "Email domain", cell: (c) => c.domain_hint ?? "—" },
    { key: "state", header: "State", cell: (c) => <Chip tone={c.is_active ? "ok" : "neutral"}>{c.is_active ? "Active" : "Off"}</Chip> },
    {
      key: "remove",
      header: "",
      align: "right",
      cell: (c) => (
        <button type="button" className="btn-outline" aria-label={`Remove ${c.provider_name}`} onClick={() => void ask(c)}>
          Remove
        </button>
      ),
    },
  ];

  return (
    <section className="page-wrap">
      <PageHeader title="Company sign-in" description="Let people sign in with your identity provider." />
      <Panel title="Connections" flush>
        <SearchTable
          caption="Sign-in connections"
          noun="connections"
          rows={query.data}
          isLoading={query.isLoading}
          error={query.isError ? { title: "Unable to load connections", detail: query.error.message } : null}
          columns={columns}
          getRowId={(c) => c.id}
          searchText={(c) => `${c.provider_name} ${c.domain_hint ?? ""}`}
          empty={{ title: "No connections", detail: "People sign in with an email and password." }}
        />
      </Panel>
      <SsoConnectionForm path={PATH} onCreated={refresh} />
      <p className="trace-note">User provisioning (SCIM) is set up on the Organization page.</p>
    </section>
  );
}
