import { Link } from "react-router-dom";

import type { RequestLogItem } from "../../api/types";
import { StatusBadge } from "../../components/ui/StatusBadge";
import { formatDateTime } from "../../lib/utils";
import { reasonLabel } from "./RefusalReasons";

interface RecentProblemsProps {
  items: RequestLogItem[] | undefined;
  failed: boolean;
}

export function RecentProblems({ items, failed }: RecentProblemsProps) {
  return (
    <section className="surface-panel" aria-labelledby="problems-title">
      <div className="panel-head">
        <h2 id="problems-title" className="section-title">Latest refused and failed requests</h2>
        <Link to="/logs" className="panel-head__link">All request logs</Link>
      </div>
      {failed ? (
        <p className="trace-note" role="alert">Unable to load recent requests.</p>
      ) : !items ? (
        <p className="trace-note">Loading recent requests...</p>
      ) : items.length === 0 ? (
        <p className="trace-note">No request has been refused or has failed.</p>
      ) : (
        <ul className="problem-list">
          {items.map((item) => {
            const blocked = item.status_code === 446 || item.policy_action === "block";
            const raw = item.policy_reason ?? item.error_message;
            // Codes such as rate_limited:user_budget are put into words; sentences are left as written.
            const detail = raw && !raw.includes(" ") ? reasonLabel(raw) : raw;
            return (
              <li key={item.id}>
                <Link to={`/logs/${item.id}`} className="problem-list__row">
                  <StatusBadge verdict={blocked ? "blocked" : "neutral"}>{blocked ? "Blocked" : "Error"}</StatusBadge>
                  <span className="problem-list__model">{item.model}</span>
                  <span className="problem-list__time">{formatDateTime(item.created_at)}</span>
                  {detail ? <span className="problem-list__detail">{detail}</span> : null}
                </Link>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
