import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { toast } from "sonner";

import { apiClient } from "../../api/client";
import type { AnalyticsResponse, CacheAnalyticsResponse, OrganizationResponse, Page, PolicyAnalyticsResponse, RequestLogItem, TeamResponse } from "../../api/types";
import { EmptyState } from "../../components/EmptyState";
import { ErrorState } from "../../components/ErrorState";
import { LoadingState } from "../../components/LoadingState";
import { BudgetBurndown } from "../../components/charts/BudgetBurndown";
import { DailyTrendChart } from "../../components/charts/DailyTrendChart";
import { TopModelsChart } from "../../components/charts/TopModelsChart";
import { KpiCard } from "../../components/ui/KpiCard";
import { PageHeader } from "../../components/ui/PageHeader";
import { useAuth } from "../../state/AuthContext";
import { cn, formatCost, formatLatency, formatNumber, formatPercent } from "../../lib/utils";
import { CostBreakdown } from "./CostBreakdown";
import { burndown, canCompare, change, shiftDay, splitPeriods, totals } from "./metrics";
import { RecentProblems } from "./RecentProblems";
import { RefusalReasons } from "./RefusalReasons";
import { UserActivity } from "./UserActivity";

/** A line through one or two days of traffic is a flat stretch and a jump, not a trend. */
const MIN_SPARKLINE_DAYS = 3;

const PERIOD_OPTIONS = [
  { label: "7 days", value: 7 },
  { label: "30 days", value: 30 },
  { label: "90 days", value: 90 },
];

function trendQuery(periodDays: number, teamId: string): string {
  const params = new URLSearchParams({ period_days: String(periodDays) });
  if (teamId) params.set("team_id", teamId);
  return `/api/v1/analytics/overview?${params.toString()}`;
}

function cacheHitTile(data: CacheAnalyticsResponse | undefined, failed: boolean, teamSelected: boolean) {
  if (teamSelected) return { value: "—", subtext: "Not tracked per team" };
  if (failed) return { value: "—", subtext: "Unable to load cache metrics" };
  if (!data) return { value: "—", subtext: undefined };
  const hits = data.exact_hits + data.semantic_hits;
  const lookups = hits + data.misses;
  if (lookups === 0) return { value: "—", subtext: "No cache lookups in this period" };
  return { value: formatPercent(hits / lookups, 0), subtext: `${formatNumber(hits)} of ${formatNumber(lookups)} lookups` };
}

export function DashboardPage() {
  const { token, user } = useAuth();
  const isAdmin = user?.role === "admin";
  const [period, setPeriod] = useState(30);
  const [teamFilter, setTeamFilter] = useState("");
  const [isExportingCompliance, setIsExportingCompliance] = useState(false);

  const teamsQuery = useQuery({
    queryKey: ["teams", token],
    queryFn: () => apiClient.get<TeamResponse[]>("/api/v1/teams", token!),
    enabled: Boolean(token) && isAdmin,
  });

  const overviewQuery = useQuery({
    queryKey: ["analytics", "overview", period, teamFilter, token],
    queryFn: () => apiClient.get<AnalyticsResponse>(trendQuery(period, teamFilter), token!),
    enabled: Boolean(token),
  });

  // The cache counters are org-wide, so there is nothing to ask for while a team is selected.
  const cacheQuery = useQuery({
    queryKey: ["analytics", "cache", period, token],
    queryFn: () => apiClient.get<CacheAnalyticsResponse>(`/api/v1/analytics/cache?period_days=${period}`, token!),
    enabled: Boolean(token) && !teamFilter,
  });

  // Neither endpoint can filter by team, so both panels are hidden while one is selected.
  const policyQuery = useQuery({
    queryKey: ["analytics", "policy", period, token],
    queryFn: () => apiClient.get<PolicyAnalyticsResponse>(`/api/v1/analytics/policy?period_days=${period}`, token!),
    enabled: Boolean(token) && !teamFilter,
  });

  const problemsQuery = useQuery({
    queryKey: ["analytics", "problems", token],
    queryFn: () => apiClient.get<Page<RequestLogItem>>("/api/v1/analytics/logs?status=error&page=1&page_size=5", token!),
    enabled: Boolean(token) && !teamFilter,
  });

  const comparable = canCompare(period);
  // Twice the window, used only for its daily trend: the second half is the previous period.
  const previousQuery = useQuery({
    queryKey: ["analytics", "overview-2x", period, teamFilter, token],
    queryFn: () => apiClient.get<AnalyticsResponse>(trendQuery(period * 2, teamFilter), token!),
    enabled: Boolean(token) && comparable,
  });

  const endIso = overviewQuery.data?.generated_at.slice(0, 10) ?? "";
  const dayOfMonth = endIso ? Number(endIso.slice(8, 10)) : 0;
  const monthQuery = useQuery({
    queryKey: ["analytics", "month", dayOfMonth, token],
    queryFn: () => apiClient.get<AnalyticsResponse>(trendQuery(dayOfMonth, ""), token!),
    enabled: Boolean(token) && dayOfMonth > 0 && !teamFilter,
  });

  const orgQuery = useQuery({
    queryKey: ["organization", "current", token],
    queryFn: () => apiClient.get<OrganizationResponse>("/api/v1/organizations/current", token!),
    enabled: Boolean(token) && isAdmin,
  });

  async function downloadComplianceReport() {
    if (!token || isExportingCompliance) return;
    try {
      setIsExportingCompliance(true);
      const blob = await apiClient.getBlob(`/api/v1/analytics/compliance/export?period_days=${period}`, token);
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "compliance-report.csv";
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to export compliance report");
    } finally {
      setIsExportingCompliance(false);
    }
  }

  if (overviewQuery.isLoading) return <LoadingState label="Loading overview metrics..." />;
  if (overviewQuery.isError)
    return (
      <ErrorState
        title="Unable to load overview"
        detail={overviewQuery.error instanceof Error ? overviewQuery.error.message : "Unknown error"}
      />
    );
  if (!overviewQuery.data) return <EmptyState title="No metrics yet" detail="Send traffic through your gateway first." />;

  const { overview, by_model, by_team, by_user, by_key, daily_trend } = overviewQuery.data;

  const hasPrevious = comparable && previousQuery.data !== undefined;
  const { current, previous } = splitPeriods(
    hasPrevious ? previousQuery.data!.daily_trend : daily_trend,
    endIso,
    period,
    hasPrevious,
  );
  const now = totals(current);
  const before = previous ? totals(previous) : null;
  const vs = `vs previous ${period} days`;

  const budget = orgQuery.data?.budget_monthly_usd != null ? Number(orgQuery.data.budget_monthly_usd) : null;
  const month = monthQuery.data ? burndown(monthQuery.data.daily_trend, endIso, budget) : null;

  // A policy block is the gateway doing its job, so it is neither a success nor a failure.
  const attempted = overview.total_requests - overview.policy_blocked_requests;
  const successRate = attempted > 0 ? overview.successful_requests / attempted : null;
  const failed = overview.failed_requests - overview.policy_blocked_requests;
  const noComparison = !comparable || before?.requests === 0;
  const showTrend = current.filter((d) => d.requests > 0).length >= MIN_SPARKLINE_DAYS;
  const series = (pick: (day: (typeof current)[number]) => number) => (showTrend ? current.map(pick) : undefined);

  const cacheTile = cacheHitTile(cacheQuery.data, cacheQuery.isError, Boolean(teamFilter));

  return (
    <section className="page-wrap">
      <PageHeader
        title="Gateway dashboard"
        description={`Last ${period} days${teamFilter ? " for the selected team" : ""}.${noComparison ? " No previous period to compare." : ""}`}
        actions={
          <div className="dash-controls">
            <div className="dash-periods" role="group" aria-label="Time period">
              {PERIOD_OPTIONS.map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => setPeriod(opt.value)}
                  aria-pressed={period === opt.value}
                  className={cn("btn-period", period === opt.value ? "btn-period-active" : "btn-period-inactive")}
                >
                  {opt.label}
                </button>
              ))}
            </div>
            {isAdmin && teamsQuery.data && teamsQuery.data.length > 0 ? (
              <select value={teamFilter} onChange={(e) => setTeamFilter(e.target.value)} className="select-filter" aria-label="Filter by team">
                <option value="">All teams</option>
                {teamsQuery.data.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.name}
                  </option>
                ))}
              </select>
            ) : null}
            <button type="button" onClick={downloadComplianceReport} disabled={isExportingCompliance || !token} className="btn-outline">
              <Download size={14} aria-hidden /> {isExportingCompliance ? "Exporting..." : "Compliance CSV"}
            </button>
          </div>
        }
      />

      <h2 className="dash-heading">Health and policy</h2>
      <section className="kpi-grid kpi-grid--governance" aria-label="Reliability and governance">
        <KpiCard label="Success rate" value={successRate != null ? formatPercent(successRate, 1) : "—"} subtext={`${formatNumber(failed)} failed, blocks not counted`} />
        <KpiCard label="Policy blocked" value={formatNumber(overview.policy_blocked_requests)} subtext="Stopped before the provider" />
        <KpiCard label="Policy flagged" value={formatNumber(overview.policy_flagged_requests)} subtext="Allowed, logged for review" />
        <KpiCard label="Cache hit rate" value={cacheTile.value} subtext={cacheTile.subtext} />
      </section>

      {teamFilter ? null : (
        <div className="grid-two-col gap-4">
          <RefusalReasons summary={policyQuery.data} failed={policyQuery.isError} blocked={overview.policy_blocked_requests} />
          <RecentProblems items={problemsQuery.data?.items} failed={problemsQuery.isError} />
        </div>
      )}

      <h2 className="dash-heading">Traffic and spend</h2>
      <section className="kpi-grid" aria-label="Key metrics">
        <KpiCard label="Requests" value={formatNumber(overview.total_requests)} delta={before ? change(now.requests, before.requests) : null} deltaLabel={vs} series={series((d) => d.requests)} />
        <KpiCard label="Cost" value={formatCost(overview.total_cost_usd)} delta={before ? change(now.cost, before.cost) : null} deltaLabel={vs} goodWhen="down" series={series((d) => d.cost_usd)} />
        <KpiCard label="Tokens" value={formatNumber(overview.total_tokens)} delta={before ? change(now.tokens, before.tokens) : null} deltaLabel={vs} series={series((d) => d.tokens)} />
        <KpiCard
          label="Avg latency"
          value={formatLatency(overview.avg_latency_ms)}
          delta={before ? change(now.avgLatencyMs, before.avgLatencyMs) : null}
          deltaLabel={vs}
          goodWhen="down"
          series={series((d) => d.avg_latency_ms)}
          subtext={overview.p95_latency_ms != null ? `p95 ${formatLatency(overview.p95_latency_ms)}` : undefined}
        />
      </section>

      <div className="grid-two-col gap-4">
        <section className="surface-panel">
          <h2 className="section-title-mb">Requests per day</h2>
          <DailyTrendChart data={current} metric="requests" label="Requests per day" />
        </section>
        <section className="surface-panel">
          <h2 className="section-title-mb">Cost per day</h2>
          <DailyTrendChart data={current} metric="cost_usd" label="Cost per day" />
        </section>
      </div>

      <div className="grid-two-col gap-4">
        <section className="surface-panel">
          <h2 className="section-title-mb">Budget burn-down this month</h2>
          {teamFilter ? (
            <p className="trace-note">The monthly budget applies to the whole organization. Choose All teams to see it.</p>
          ) : month ? (
            <>
              <BudgetBurndown burndown={month} />
              {month.budget == null ? (
                <p className="trace-note">No monthly budget is set. Add one in Organization settings to track spend against it.</p>
              ) : null}
            </>
          ) : monthQuery.isError ? (
            <p className="trace-note" role="alert">Unable to load this month's spend.</p>
          ) : (
            <p className="trace-note">Loading this month's spend...</p>
          )}
        </section>

        <section className="surface-panel">
          <h2 className="section-title-mb">Top models by cost</h2>
          <TopModelsChart data={(by_model ?? []).filter((m) => m.cost_usd > 0)} />
        </section>
      </div>

      {isAdmin ? <UserActivity users={by_user ?? []} since={shiftDay(endIso, 1 - period)} /> : null}
      {isAdmin ? <CostBreakdown byKey={by_key ?? []} byTeam={by_team ?? []} /> : null}
    </section>
  );
}
