import { useNavigate, useParams } from "react-router-dom";

import { Chip } from "../../components/screen/Chip";
import { Panel } from "../../components/screen/Panel";
import { SearchTable } from "../../components/screen/SearchTable";
import { useApi } from "../../components/screen/useApi";
import type { Column } from "../../components/ui/DataTable";
import { PageHeader } from "../../components/ui/PageHeader";
import { formatDateTime } from "../../lib/utils";
import { IncidentPanel } from "./IncidentPanel";
import { INCIDENT_ACTION, INCIDENT_STATE, INCIDENTS_PATH, type Incident, type IncidentPage } from "./incidents";

/** The most the incidents API returns at once. */
const LIMIT = 200;

const COLUMNS: Column<Incident>[] = [
  { key: "when", header: "When", nowrap: true, cell: (r) => formatDateTime(r.created_at) },
  { key: "what", header: "What", cell: (r) => r.rule_name },
  { key: "person", header: "Person", cell: (r) => r.person ?? "—" },
  { key: "action", header: "Action", cell: (r) => <Chip tone={INCIDENT_ACTION[r.action_taken].tone}>{INCIDENT_ACTION[r.action_taken].text}</Chip> },
  { key: "state", header: "State", cell: (r) => <Chip tone={INCIDENT_STATE[r.state].tone}>{INCIDENT_STATE[r.state].text}</Chip> },
];

export function IncidentsPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const query = useApi<IncidentPage>(`${INCIDENTS_PATH}?limit=${LIMIT}`);
  const hidden = query.data ? query.data.total - query.data.items.length : 0;

  return (
    <section className="page-wrap">
      <PageHeader title="Incidents" description="What the rules and the policy caught." />
      <Panel flush>
        <SearchTable
          caption="Incidents"
          noun="incidents"
          rows={query.data?.items}
          isLoading={query.isLoading}
          error={query.error ? { title: "Unable to load incidents", detail: query.error.message } : null}
          columns={COLUMNS}
          getRowId={(r) => r.id}
          searchText={(r) => `${r.rule_name} ${r.person ?? ""}`}
          onRowClick={(r) => navigate(`/incidents/${r.id}`)}
          empty={{ title: "No incidents", detail: "Nothing has matched a rule or been stopped by the policy." }}
        />
      </Panel>
      {hidden > 0 ? <p className="trace-note">Showing the newest {LIMIT}. {hidden} older incidents are not listed.</p> : null}
      {id ? <IncidentPanel id={id} onClose={() => navigate("/incidents")} /> : null}
    </section>
  );
}
