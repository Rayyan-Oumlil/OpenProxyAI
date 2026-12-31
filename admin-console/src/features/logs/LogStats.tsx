import type { AnalyticsResponse } from "../../api/types";
import { StatStrip } from "../../components/screen/StatStrip";
import { useApi } from "../../components/screen/useApi";
import { formatLatency, formatNumber } from "../../lib/utils";

export function LogStats({ periodDays }: { periodDays: number }) {
  const query = useApi<AnalyticsResponse>(`/api/v1/analytics/overview?period_days=${periodDays}`);
  if (query.isError) return <p className="trace-note">The figures for this period could not be loaded.</p>;
  const totals = query.data?.overview;
  if (!totals) return null;

  return (
    <StatStrip
      stats={[
        { label: `Requests, ${periodDays} days`, value: formatNumber(totals.total_requests) },
        {
          label: "Failed",
          value: formatNumber(Math.max(totals.failed_requests - totals.policy_blocked_requests, 0)),
          note: "The provider returned an error",
          to: "/logs?result=failed",
        },
        {
          label: "Average latency",
          value: formatLatency(totals.avg_latency_ms),
          note: totals.p95_latency_ms == null ? undefined : `95 in 100 within ${formatLatency(totals.p95_latency_ms)}`,
          to: "/performance",
        },
      ]}
    />
  );
}
