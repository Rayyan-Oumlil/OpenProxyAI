import { Link } from "react-router-dom";

import type { Page, RequestLogItem } from "../../api/types";
import { Panel } from "../../components/screen/Panel";
import { useApi } from "../../components/screen/useApi";
import { StatusBadge, verdictForPolicyAction } from "../../components/ui/StatusBadge";
import { formatDateTime } from "../../lib/utils";
import { incidentReason } from "./IncidentsPage";

const SHOWN = 3;
const path = (action: string) => `/api/v1/analytics/logs?policy_action=${action}&page=1&page_size=${SHOWN}`;

export function LatestIncidents() {
  const stopped = useApi<Page<RequestLogItem>>(path("block"));
  const flagged = useApi<Page<RequestLogItem>>(path("log_only"));
  const failed = stopped.error ?? flagged.error;
  const rows =
    stopped.data && flagged.data
      ? [...stopped.data.items, ...flagged.data.items].sort((a, b) => b.created_at.localeCompare(a.created_at)).slice(0, SHOWN)
      : undefined;

  return (
    <Panel title="Latest incidents" action={<Link to="/incidents">All incidents</Link>}>
      {failed ? <p role="alert">Unable to load incidents: {failed.message}</p> : null}
      {!failed && !rows ? <p className="trace-note">Loading incidents…</p> : null}
      {rows?.length === 0 ? <p className="trace-note">Nothing was stopped or flagged.</p> : null}
      {rows && rows.length > 0 ? (
        <ul className="plain-list">
          {rows.map((row) => (
            <li key={row.id}>
              <StatusBadge verdict={verdictForPolicyAction(row.policy_action)} />
              <span className="plain-list__main">
                {incidentReason(row)}
                <br />
                <span className="text-muted">
                  {row.model} · {formatDateTime(row.created_at)}
                </span>
              </span>
              <Link className="btn-link" to={`/incidents/${row.id}`} aria-label={`Review ${incidentReason(row)}, ${formatDateTime(row.created_at)}`}>
                Review
              </Link>
            </li>
          ))}
        </ul>
      ) : null}
    </Panel>
  );
}
