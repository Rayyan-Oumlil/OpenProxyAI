import { useNavigate, useParams } from "react-router-dom";

import type { Page, RequestLogItem } from "../../api/types";
import { Chip } from "../../components/screen/Chip";
import { Panel } from "../../components/screen/Panel";
import { SearchTable } from "../../components/screen/SearchTable";
import { useApi } from "../../components/screen/useApi";
import type { Column } from "../../components/ui/DataTable";
import { PageHeader } from "../../components/ui/PageHeader";
import { StatusBadge, verdictForPolicyAction } from "../../components/ui/StatusBadge";
import { formatDateTime } from "../../lib/utils";
import { reasonLabel } from "../dashboard/RefusalReasons";
import { IncidentPanel } from "./IncidentPanel";
import { INCIDENT_STATE, useIncidentReviews } from "./useIncidentReviews";
import { showSamples } from "../../samples";

/** The most the logs API returns at once. */
const LIMIT = 100;
const logsPath = (action: string) => `/api/v1/analytics/logs?policy_action=${action}&page=1&page_size=${LIMIT}`;

export const incidentReason = (row: RequestLogItem): string => (row.policy_reason ? reasonLabel(row.policy_reason) : "No recorded reason");

const COLUMNS: Column<RequestLogItem>[] = [
  { key: "when", header: "When", nowrap: true, cell: (r) => formatDateTime(r.created_at) },
  { key: "what", header: "What", cell: incidentReason },
  { key: "model", header: "Model", mono: true, cell: (r) => r.model },
  { key: "action", header: "Action", cell: (r) => <StatusBadge verdict={verdictForPolicyAction(r.policy_action)} /> },
];

export function IncidentsPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const stopped = useApi<Page<RequestLogItem>>(logsPath("block"));
  const flagged = useApi<Page<RequestLogItem>>(logsPath("log_only"));
  const { stateOf } = useIncidentReviews();
  const stateColumn: Column<RequestLogItem> = {
    key: "state",
    header: "State",
    cell: (r) => <Chip tone={INCIDENT_STATE[stateOf(r.id)].tone}>{INCIDENT_STATE[stateOf(r.id)].text}</Chip>,
  };

  const failed = stopped.error ?? flagged.error;
  const loaded = stopped.data && flagged.data;
  const rows = loaded
    ? [...stopped.data.items, ...flagged.data.items].sort((a, b) => b.created_at.localeCompare(a.created_at))
    : undefined;
  const hidden = loaded ? stopped.data.total + flagged.data.total - (rows?.length ?? 0) : 0;

  return (
    <section className="page-wrap">
      <PageHeader title="Incidents" description="Requests the policy stopped or flagged." />
      <Panel flush>
        <SearchTable
          caption="Stopped and flagged requests"
          noun="incidents"
          rows={rows}
          isLoading={!loaded && !failed}
          error={failed ? { title: "Unable to load incidents", detail: failed.message } : null}
          columns={showSamples() ? [...COLUMNS, stateColumn] : COLUMNS}
          getRowId={(r) => r.id}
          searchText={(r) => `${incidentReason(r)} ${r.model}`}
          onRowClick={(r) => navigate(`/incidents/${r.id}`)}
          empty={{ title: "Nothing was stopped or flagged", detail: "The policy has not acted on any request." }}
        />
      </Panel>
      {hidden > 0 ? <p className="trace-note">Showing the newest of each kind. {hidden} older ones are in the request logs.</p> : null}
      {id ? <IncidentPanel id={id} onClose={() => navigate("/incidents")} /> : null}
    </section>
  );
}
