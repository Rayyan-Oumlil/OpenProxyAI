import { Link } from "react-router-dom";

import { Chip } from "../../components/screen/Chip";
import { Panel } from "../../components/screen/Panel";
import { useApi } from "../../components/screen/useApi";
import { formatDateTime } from "../../lib/utils";
import { INCIDENT_ACTION, INCIDENTS_PATH, type IncidentPage } from "./incidents";

const SHOWN = 3;

export function LatestIncidents() {
  const { data, error } = useApi<IncidentPage>(`${INCIDENTS_PATH}?limit=${SHOWN}`);

  return (
    <Panel title="Latest incidents" action={<Link to="/incidents">All incidents</Link>}>
      {error ? <p role="alert">Unable to load incidents: {error.message}</p> : null}
      {!error && !data ? <p className="trace-note">Loading incidents…</p> : null}
      {data?.items.length === 0 ? <p className="trace-note">Nothing has been caught.</p> : null}
      {data && data.items.length > 0 ? (
        <ul className="plain-list">
          {data.items.map((row) => (
            <li key={row.id}>
              <Chip tone={INCIDENT_ACTION[row.action_taken].tone}>{INCIDENT_ACTION[row.action_taken].text}</Chip>
              <span className="plain-list__main">
                {row.rule_name}
                <br />
                <span className="text-muted">
                  {row.person ?? "Unknown"} · {formatDateTime(row.created_at)}
                </span>
              </span>
              <Link className="btn-link" to={`/incidents/${row.id}`} aria-label={`Review ${row.rule_name}, ${formatDateTime(row.created_at)}`}>
                Review
              </Link>
            </li>
          ))}
        </ul>
      ) : null}
    </Panel>
  );
}
