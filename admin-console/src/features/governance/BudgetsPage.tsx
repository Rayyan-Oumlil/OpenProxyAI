import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { apiClient } from "../../api/client";
import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { SearchTable } from "../../components/screen/SearchTable";
import { StatStrip, type Stat } from "../../components/screen/StatStrip";
import { useApi } from "../../components/screen/useApi";
import type { Column } from "../../components/ui/DataTable";
import { PageHeader } from "../../components/ui/PageHeader";
import { formatCost, formatPercent } from "../../lib/utils";
import { useAuth } from "../../state/AuthContext";

export const BUDGETS_PATH = "/api/v1/budgets";

type Line = { scope: "company" | "team" | "person"; id: string; name: string; spent_usd: number; limit_usd: number | null; share: number | null };
type Budgets = { company: Line; teams: Line[]; people: Line[] };

const columns = (who: string): Column<Line>[] => [
  { key: "name", header: who, cell: (row) => row.name },
  { key: "budget", header: "Monthly budget", align: "right", mono: true, cell: (row) => (row.limit_usd == null ? "None" : formatCost(row.limit_usd)) },
  { key: "spent", header: "Spent this month", align: "right", mono: true, cell: (row) => formatCost(row.spent_usd) },
  { key: "used", header: "Used", align: "right", mono: true, cell: (row) => (row.share == null ? "—" : formatPercent(row.share, 0)) },
];

function companyStats({ limit_usd: budget, spent_usd: spent, share }: Line): Stat[] {
  if (budget == null) return [{ label: "Company budget", value: "No company budget" }, { label: "Spent this month", value: formatCost(spent) }];
  return [
    { label: "Company budget", value: formatCost(budget), note: "Each calendar month (UTC)" },
    { label: "Spent this month", value: formatCost(spent), note: budget > 0 && share != null ? `${formatPercent(share, 0)} of the budget` : undefined },
    { label: "Left", value: formatCost(Math.max(budget - spent, 0)) },
  ];
}

const keyOf = (line: Line) => `${line.scope}/${line.id}`;

function SetBudget({ budgets }: { budgets: Budgets }) {
  const { token } = useAuth();
  const client = useQueryClient();
  const [whose, setWhose] = useState(keyOf(budgets.company));
  const [limit, setLimit] = useState("");
  const save = useMutation({
    mutationFn: () => apiClient.put(`${BUDGETS_PATH}/${whose}`, { limit_usd: limit === "" ? null : Number(limit) }, token!),
    onSuccess: () => client.invalidateQueries({ queryKey: ["api"] }),
  });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate();
  };

  return (
    <form className="composer__row" onSubmit={submit}>
      <label className="inline-control">
        Whose budget
        <select value={whose} onChange={(e) => setWhose(e.target.value)}>
          <option value={keyOf(budgets.company)}>The company</option>
          {[...budgets.teams, ...budgets.people].map((line) => (
            <option key={keyOf(line)} value={keyOf(line)}>
              {line.name}
            </option>
          ))}
        </select>
      </label>
      <label className="inline-control">
        Monthly limit in dollars
        <input type="number" min={0} step="0.01" value={limit} placeholder="Empty: no limit" onChange={(e) => setLimit(e.target.value)} />
      </label>
      <button type="submit" disabled={save.isPending}>
        Save limit
      </button>
      {save.isError ? <p role="alert">{save.error instanceof Error ? save.error.message : "Could not save the limit"}</p> : null}
    </form>
  );
}

export function BudgetsPage() {
  const budgets = useApi<Budgets>(BUDGETS_PATH);

  return (
    <section className="page-wrap">
      <PageHeader title="Budgets" description="What the company, each team and each person may spend in a month." />
      <Loaded query={budgets}>
        {(data) => (
          <>
            <StatStrip stats={companyStats(data.company)} />
            <Panel title="Set a limit">
              <SetBudget budgets={data} />
            </Panel>
            <Panel title="Team budgets" flush>
              <SearchTable caption="Team budgets" noun="teams" rows={data.teams} columns={columns("Team")} getRowId={(row) => row.id} searchText={(row) => row.name} empty={{ title: "No teams yet", detail: "Create one on the Teams page to give it a budget." }} />
            </Panel>
            <Panel title="Personal budgets" flush>
              <SearchTable caption="Personal budgets" noun="people" rows={data.people} columns={columns("Person")} getRowId={(row) => row.id} searchText={(row) => row.name} empty={{ title: "No people yet", detail: "Invite someone on the Users and roles page." }} />
            </Panel>
          </>
        )}
      </Loaded>
      <Panel title="When a limit is reached">
        <p>New requests are refused until the next month starts or the budget is raised. This applies whether the policy is enforcing or only recording. You are told at 80% and 100%.</p>
      </Panel>
    </section>
  );
}
