import { Link } from "react-router-dom";

import type { AnalyticsResponse, OrganizationResponse, TeamResponse } from "../../api/types";
import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { SearchTable } from "../../components/screen/SearchTable";
import { StatStrip, type Stat } from "../../components/screen/StatStrip";
import { useApi } from "../../components/screen/useApi";
import type { Column } from "../../components/ui/DataTable";
import { PageHeader } from "../../components/ui/PageHeader";
import { formatCost, formatPercent } from "../../lib/utils";

interface TeamBudget {
  team: TeamResponse;
  spent: number;
}

const limitOf = (row: TeamBudget) => (row.team.budget_monthly_usd == null ? null : Number(row.team.budget_monthly_usd));

const COLUMNS: Column<TeamBudget>[] = [
  { key: "team", header: "Team", cell: ({ team }) => team.name },
  { key: "budget", header: "Monthly budget", align: "right", mono: true, cell: (row) => (limitOf(row) == null ? "None" : formatCost(limitOf(row)!)) },
  { key: "spent", header: "Spent this month", align: "right", mono: true, cell: (row) => formatCost(row.spent) },
  {
    key: "used",
    header: "Used",
    align: "right",
    mono: true,
    cell: (row) => {
      const limit = limitOf(row);
      return limit ? formatPercent(row.spent / limit, 0) : "—";
    },
  },
];

function companyStats(budget: number | null, spent: number): Stat[] {
  if (budget == null) return [{ label: "Company budget", value: "No company budget" }, { label: "Spent this month", value: formatCost(spent) }];
  return [
    { label: "Company budget", value: formatCost(budget), note: "Each calendar month (UTC)" },
    { label: "Spent this month", value: formatCost(spent), note: budget > 0 ? `${formatPercent(spent / budget, 0)} of the budget` : undefined },
    { label: "Left", value: formatCost(Math.max(budget - spent, 0)) },
  ];
}

export function BudgetsPage() {
  const org = useApi<OrganizationResponse>("/api/v1/organizations/current");
  const month = useApi<AnalyticsResponse>(`/api/v1/analytics/overview?period_days=${new Date().getUTCDate()}`);
  const teams = useApi<TeamResponse[]>("/api/v1/teams");

  return (
    <section className="page-wrap">
      <PageHeader
        title="Budgets"
        description="What the company and each team may spend in a month."
        actions={
          <Link to="/organization-settings" className="btn-link btn-link--primary">
            Edit company budget
          </Link>
        }
      />
      <Loaded query={org}>
        {({ budget_monthly_usd }) => (
          <Loaded query={month}>
            {({ overview }) => <StatStrip stats={companyStats(budget_monthly_usd == null ? null : Number(budget_monthly_usd), overview.total_cost_usd)} />}
          </Loaded>
        )}
      </Loaded>
      <Panel title="Team budgets" action={<Link to="/teams">Edit in Teams</Link>} flush>
        <Loaded query={teams}>
          {(list) => (
            <Loaded query={month}>
              {({ by_team }) => (
                <SearchTable
                  caption="Team budgets"
                  noun="teams"
                  rows={list.map((team) => ({ team, spent: by_team.find((t) => t.team_id === team.id)?.cost_usd ?? 0 }))}
                  columns={COLUMNS}
                  getRowId={(row) => row.team.id}
                  searchText={(row) => row.team.name}
                  empty={{ title: "No teams yet", detail: "Create one on the Teams page to give it a budget." }}
                />
              )}
            </Loaded>
          )}
        </Loaded>
      </Panel>
      <Panel title="When a limit is reached">
        <p>New requests are refused until the next month starts or the budget is raised. This applies whether the policy is enforcing or only recording.</p>
      </Panel>
    </section>
  );
}
