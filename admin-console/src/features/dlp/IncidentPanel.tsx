import { Link } from "react-router-dom";

import type { RequestLogDetail } from "../../api/types";
import { Chip } from "../../components/screen/Chip";
import { Loaded } from "../../components/screen/Loaded";
import { SidePanel } from "../../components/screen/SidePanel";
import { useApi } from "../../components/screen/useApi";
import { StatusBadge, verdictForPolicyAction } from "../../components/ui/StatusBadge";
import { formatDateTime } from "../../lib/utils";
import { showSamples } from "../../samples";
import { reasonLabel } from "../dashboard/RefusalReasons";
import { INCIDENT_STATE, useIncidentReviews } from "./useIncidentReviews";

function ReviewActions({ id }: { id: string }) {
  const { stateOf, mark } = useIncidentReviews();
  const state = stateOf(id);
  return (
    <div className="row-actions">
      <Chip tone={INCIDENT_STATE[state].tone}>{INCIDENT_STATE[state].text}</Chip>
      {state === "open" ? (
        <>
          <button type="button" className="btn-outline" onClick={() => mark(id, "false_alarm")}>
            Mark as false alarm
          </button>
          <button type="button" className="btn-outline" onClick={() => mark(id, "closed")}>
            Close incident
          </button>
        </>
      ) : (
        <button type="button" className="btn-outline" onClick={() => mark(id, "open")}>
          Reopen incident
        </button>
      )}
    </div>
  );
}

export function IncidentPanel({ id, onClose }: { id: string; onClose: () => void }) {
  const query = useApi<RequestLogDetail>(`/api/v1/analytics/logs/${id}`);
  const reason = query.data?.policy_reason;

  return (
    <SidePanel open title={reason ? reasonLabel(reason) : "Incident"} onClose={onClose}>
      <Loaded query={query}>
        {(log) => (
          <>
            <p className="row-actions">
              <StatusBadge verdict={verdictForPolicyAction(log.policy_action)} />
              <span className="text-muted">{formatDateTime(log.created_at)}</span>
            </p>
            <dl className="facts">
              <div>
                <dt>Model asked for</dt>
                <dd>{log.model}</dd>
              </div>
              <div>
                <dt>Rules that fired</dt>
                <dd>{log.policy_triggered_rules?.length ? log.policy_triggered_rules.join(", ") : "—"}</dd>
              </div>
              <div>
                <dt>Error returned</dt>
                <dd>{log.error_message ?? "—"}</dd>
              </div>
            </dl>
            <div className="row-actions">
              <Link to={`/logs/${log.id}`} className="btn-link btn-link--primary">
                Open full trace
              </Link>
              <Link to="/rules" className="btn-link">
                See the rules
              </Link>
            </div>
          </>
        )}
      </Loaded>
      {showSamples() ? <ReviewActions id={id} /> : null}
    </SidePanel>
  );
}
