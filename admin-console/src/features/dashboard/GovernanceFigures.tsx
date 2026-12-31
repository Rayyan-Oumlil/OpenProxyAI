import { StatStrip, type Stat } from "../../components/screen/StatStrip";
import { formatCost, formatNumber } from "../../lib/utils";

interface GovernanceFiguresProps {
  /** Undefined for people who may not see other users. */
  users: number | undefined;
  models: { provider: string }[];
  requests: number;
  cost: number;
  budget: number | null;
}

export function GovernanceFigures({ users, models, requests, cost, budget }: GovernanceFiguresProps) {
  const providers = new Set(models.map((m) => m.provider)).size;
  const stats: Stat[] = [
    ...(users === undefined ? [] : [{ label: "Active people and agents", value: formatNumber(users), note: "Sent a request in this period", to: "/users-roles" }]),
    { label: "Models in use", value: formatNumber(models.length), note: `${providers} ${providers === 1 ? "provider" : "providers"}`, to: "/model-registry" },
    { label: "Cost per request", value: requests > 0 ? formatCost(cost / requests) : "—", to: "/analytics-query" },
    { label: "Monthly budget", value: budget === null ? "Not set" : formatCost(budget), to: "/budgets" },
  ];
  return <StatStrip label="Usage" stats={stats} />;
}
