import { Link } from "react-router-dom";

import type { CostByUser } from "../../api/types";
import { DataTable, type Column } from "../../components/ui/DataTable";
import { formatCost, formatDateTime, formatNumber } from "../../lib/utils";

interface UserActivityProps {
  users: CostByUser[];
  /** First day of the dashboard's period, so the logs a row opens match its counts. */
  since: string;
}

export function UserActivity({ users, since }: UserActivityProps) {
  if (users.length === 0) return null;
  const logs = (userId: string) => `/logs?user_id=${userId}&start_date=${since}`;
  const columns: Column<CostByUser>[] = [
    { key: "user", header: "User", cell: (u) => <Link to={logs(u.user_id)} className="panel-head__link">{u.email}</Link> },
    { key: "requests", header: "Requests", align: "right", mono: true, cell: (u) => formatNumber(u.requests) },
    {
      key: "problems",
      header: "Refused",
      align: "right",
      mono: true,
      cell: (u) =>
        u.blocked > 0 ? (
          <Link to={`${logs(u.user_id)}&status=error`} className="panel-head__link" aria-label={`${formatNumber(u.blocked)} refused: see ${u.email}'s refused and failed requests`}>
            {formatNumber(u.blocked)}
          </Link>
        ) : (
          "0"
        ),
    },
    { key: "failed", header: "Failed", align: "right", mono: true, cell: (u) => formatNumber(u.failed) },
    { key: "cost", header: "Cost", align: "right", mono: true, cell: (u) => formatCost(u.cost_usd) },
    { key: "last", header: "Last request", nowrap: true, cell: (u) => (u.last_request_at ? formatDateTime(u.last_request_at) : "—") },
  ];

  return (
    <section className="surface-panel" aria-labelledby="users-title">
      <h2 id="users-title" className="section-title-mb">User activity</h2>
      <DataTable caption="User activity" columns={columns} rows={users} getRowId={(u) => u.user_id} empty={{ title: "No user activity", detail: "" }} density="compact" />
    </section>
  );
}
