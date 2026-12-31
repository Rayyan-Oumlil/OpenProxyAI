import { StatStrip, type Stat } from "../../components/screen/StatStrip";
import { periodStart } from "../../components/screen/format";
import { useApi } from "../../components/screen/useApi";
import { formatCost, formatNumber, formatPercent } from "../../lib/utils";

interface GovernanceFiguresProps {
  /** Undefined for people who may not see other users. */
  users: number | undefined;
  models: { provider: string }[];
  requests: number;
  cost: number;
  budget: number | null;
  periodDays?: number;
}

type Governance = { cost_per_request_change: number | null; budget_share: number | null };

export function GovernanceFigures({ users, models, requests, cost, budget, periodDays = 30 }: GovernanceFiguresProps) {
  const { data } = useApi<Governance>(`/api/v1/overview/governance?from=${periodStart(periodDays)}`);
  const change = data?.cost_per_request_change;
  const share = data?.budget_share;
  const moved = change == null ? undefined : `${formatPercent(Math.abs(change), 0)} ${change < 0 ? "less" : "more"} than the ${periodDays} days before`;
  const providers = new Set(models.map((m) => m.provider)).size;
  const stats: Stat[] = [
    ...(users === undefined ? [] : [{ label: "Active people and agents", value: formatNumber(users), note: "Sent a request in this period", to: "/users-roles" }]),
    { label: "Models in use", value: formatNumber(models.length), note: `${providers} ${providers === 1 ? "provider" : "providers"}`, to: "/model-registry" },
    { label: "Cost per request", value: requests > 0 ? formatCost(cost / requests) : "—", note: moved, to: "/analytics-query" },
    { label: "Monthly budget", value: budget === null ? "Not set" : formatCost(budget), note: share == null ? undefined : `${formatPercent(share, 0)} used this month`, to: "/budgets" },
  ];
  return <StatStrip label="Usage" stats={stats} />;
}
