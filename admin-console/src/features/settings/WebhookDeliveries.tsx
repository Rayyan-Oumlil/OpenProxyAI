import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { apiClient } from "../../api/client";
import type { Page } from "../../api/types";
import { Chip } from "../../components/screen/Chip";
import { Panel } from "../../components/screen/Panel";
import { SearchTable } from "../../components/screen/SearchTable";
import { useApi } from "../../components/screen/useApi";
import type { Column } from "../../components/ui/DataTable";
import { useAuth } from "../../state/AuthContext";
import { formatDateTime } from "../../lib/utils";

interface Delivery {
  id: string;
  event_type: string;
  status: string;
  http_status: number | null;
  attempt_count: number;
  created_at: string;
}

export function WebhookDeliveries({ path }: { path: string }) {
  const { token } = useAuth();
  const client = useQueryClient();
  const listPath = `${path}?page=1&page_size=50`;
  const query = useApi<Page<Delivery>>(listPath);

  const retry = useMutation({
    mutationFn: (id: string) => apiClient.post(`${path}/${id}/retry`, {}, token!),
    onSuccess: () => client.invalidateQueries({ queryKey: ["api", listPath] }),
    onError: (error) => toast.error(error instanceof Error ? error.message : "Retry failed"),
  });

  const columns: Column<Delivery>[] = [
    { key: "when", header: "When", nowrap: true, cell: (d) => formatDateTime(d.created_at) },
    { key: "event", header: "Event", mono: true, cell: (d) => d.event_type },
    { key: "status", header: "Result", cell: (d) => <Chip tone={d.status === "delivered" ? "ok" : "err"}>{d.status}</Chip> },
    { key: "http", header: "HTTP", align: "right", mono: true, cell: (d) => d.http_status ?? "—" },
    { key: "attempts", header: "Attempts", align: "right", mono: true, cell: (d) => d.attempt_count },
    {
      key: "retry",
      header: "",
      align: "right",
      cell: (d) =>
        d.status === "delivered" ? null : (
          <button type="button" className="btn-outline" onClick={() => retry.mutate(d.id)} disabled={retry.isPending}>
            Retry
          </button>
        ),
    },
  ];

  return (
    <Panel title="Recent deliveries" flush>
      <SearchTable
        caption="Webhook deliveries"
        noun="deliveries"
        rows={query.data?.items}
        isLoading={query.isLoading}
        error={query.isError ? { title: "Unable to load deliveries", detail: query.error.message } : null}
        columns={columns}
        getRowId={(d) => d.id}
        searchText={(d) => `${d.event_type} ${d.status}`}
        empty={{ title: "Nothing sent yet", detail: "Deliveries appear here once an event is sent." }}
      />
    </Panel>
  );
}
