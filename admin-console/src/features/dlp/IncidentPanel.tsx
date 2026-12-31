import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";

import { apiClient } from "../../api/client";
import { Chip } from "../../components/screen/Chip";
import { Loaded } from "../../components/screen/Loaded";
import { SidePanel } from "../../components/screen/SidePanel";
import { useApi } from "../../components/screen/useApi";
import { formatDateTime } from "../../lib/utils";
import { useAuth } from "../../state/AuthContext";
import { INCIDENT_ACTION, INCIDENT_STATE, INCIDENTS_PATH, type Incident, type IncidentState } from "./incidents";

function ReviewActions({ id, state }: { id: string; state: IncidentState }) {
  const { token } = useAuth();
  const client = useQueryClient();
  const mark = useMutation({
    mutationFn: (next: IncidentState) => apiClient.patch(`${INCIDENTS_PATH}/${id}`, { state: next }, token!),
    onSuccess: () => client.invalidateQueries({ queryKey: ["api"] }),
  });
  const button = (next: IncidentState, label: string) => (
    <button type="button" className="btn-outline" disabled={mark.isPending} onClick={() => mark.mutate(next)}>
      {label}
    </button>
  );

  return (
    <div className="row-actions">
      <Chip tone={INCIDENT_STATE[state].tone}>{INCIDENT_STATE[state].text}</Chip>
      {state === "open" || state === "review" ? (
        <>
          {state === "open" ? button("review", "Start review") : null}
          {button("false_positive", "Mark as false alarm")}
          {button("closed", "Close incident")}
        </>
      ) : (
        button("open", "Reopen incident")
      )}
      {mark.isError ? <p role="alert">{mark.error instanceof Error ? mark.error.message : "Could not save"}</p> : null}
    </div>
  );
}

export function IncidentPanel({ id, onClose }: { id: string; onClose: () => void }) {
  const query = useApi<Incident>(`${INCIDENTS_PATH}/${id}`);

  return (
    <SidePanel open title={query.data?.rule_name ?? "Incident"} onClose={onClose}>
      <Loaded query={query}>
        {(incident) => (
          <>
            <p className="row-actions">
              <Chip tone={INCIDENT_ACTION[incident.action_taken].tone}>{INCIDENT_ACTION[incident.action_taken].text}</Chip>
              <span className="text-muted">{formatDateTime(incident.created_at)}</span>
            </p>
            <dl className="facts">
              <div>
                <dt>Person</dt>
                <dd>{incident.person ?? "—"}</dd>
              </div>
              <div>
                <dt>Severity</dt>
                <dd>{incident.severity}</dd>
              </div>
              <div>
                <dt>Text around the match</dt>
                <dd>{incident.excerpt_masked || "—"}</dd>
              </div>
            </dl>
            <div className="row-actions">
              {incident.log_id ? (
                <Link to={`/logs/${incident.log_id}`} className="btn-link btn-link--primary">
                  Open full trace
                </Link>
              ) : null}
              <Link to="/rules" className="btn-link">
                See the rules
              </Link>
            </div>
            <ReviewActions id={incident.id} state={incident.state} />
          </>
        )}
      </Loaded>
    </SidePanel>
  );
}
