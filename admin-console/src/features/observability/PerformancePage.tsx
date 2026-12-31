import type { AnalyticsResponse, ProviderKeyResponse, UsageOverview } from "../../api/types";
import { Chip, type Tone } from "../../components/screen/Chip";
import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { usePeriod } from "../../components/screen/period";
import { PeriodPicker } from "../../components/screen/PeriodPicker";
import { SearchTable } from "../../components/screen/SearchTable";
import { StatStrip, type Stat } from "../../components/screen/StatStrip";
import { TrendBars } from "../../components/screen/TrendBars";
import { periodStart, shortDay } from "../../components/screen/format";
import { useApi } from "../../components/screen/useApi";
import type { Column } from "../../components/ui/DataTable";
import { PageHeader } from "../../components/ui/PageHeader";
import { formatLatency, formatNumber, formatPercent } from "../../lib/utils";
import { keyState, type KeyHealth } from "../providers/health";

type Point = { at: string; value: number };
type Performance = { by_hour: number[]; failures: Point[] };

const TONES: Record<KeyHealth, Tone> = { healthy: "ok", degraded: "warn", down: "err", unknown: "neutral", disabled: "neutral" };

function stats(o: UsageOverview): Stat[] {
  const attempted = o.total_requests - o.policy_blocked_requests;
  const failed = Math.max(o.failed_requests - o.policy_blocked_requests, 0);
  const latency = (ms: number | null | undefined) => (ms == null ? "—" : formatLatency(ms));
  return [
    { label: "Median latency", value: latency(o.p50_latency_ms) },
    { label: "95 in 100 within", value: latency(o.p95_latency_ms) },
    { label: "99 in 100 within", value: latency(o.p99_latency_ms) },
    { label: "Failure rate", value: attempted > 0 ? formatPercent(failed / attempted, 1) : "—", note: `${formatNumber(failed)} failed, blocks not counted`, to: "/logs?result=failed" },
  ];
}

export function PerformancePage() {
  const [period, setPeriod] = usePeriod();
  const overview = useApi<AnalyticsResponse>(`/api/v1/analytics/overview?period_days=${period}`);
  const keys = useApi<ProviderKeyResponse[]>("/api/v1/provider-keys");
  const detail = useApi<Performance>(`/api/v1/analytics/performance?from=${periodStart(period)}`);
  const now = keys.dataUpdatedAt;

  const columns: Column<ProviderKeyResponse>[] = [
    { key: "provider", header: "Provider", cell: (k) => k.provider },
    { key: "key", header: "Key", cell: (k) => k.key_alias },
    { key: "latency", header: "99 in 100 within", align: "right", mono: true, cell: (k) => (k.latency_p99_ms == null ? "—" : formatLatency(k.latency_p99_ms)) },
    { key: "errors", header: "Error rate", align: "right", mono: true, cell: (k) => (k.error_rate == null ? "—" : formatPercent(k.error_rate, 1)) },
    { key: "state", header: "State", cell: (k) => <Chip tone={TONES[keyState(k, now).health]}>{keyState(k, now).label}</Chip> },
  ];

  return (
    <section className="page-wrap">
      <PageHeader title="Performance" description="Latency, failures and provider health." actions={<PeriodPicker value={period} onChange={setPeriod} />} />
      <Loaded query={overview}>
        {({ overview: totals, daily_trend }) => (
          <>
            <StatStrip stats={stats(totals)} />
            <div className="split">
              <Panel title="Requests per day">
                <TrendBars name="Requests per day" format={(v) => formatNumber(Math.round(v))} points={daily_trend.map((d) => ({ label: shortDay(d.date), value: d.requests }))} />
              </Panel>
              <Panel title="Average latency per day">
                <TrendBars name="Average latency per day" format={(v) => formatLatency(v)} points={daily_trend.map((d) => ({ label: shortDay(d.date), value: d.avg_latency_ms }))} />
              </Panel>
            </div>
          </>
        )}
      </Loaded>
      <Loaded query={detail}>
        {({ by_hour, failures }) => (
          <div className="split">
            <Panel title="Requests by hour of day (UTC)">
              <TrendBars name="Requests by hour of day" format={(v) => formatNumber(Math.round(v))} points={by_hour.map((value, hour) => ({ label: `${String(hour).padStart(2, "0")}:00`, value }))} />
            </Panel>
            <Panel title="Failures per day">
              <TrendBars name="Failures per day" format={(v) => formatNumber(Math.round(v))} points={failures.map((p) => ({ label: shortDay(p.at), value: p.value }))} />
            </Panel>
          </div>
        )}
      </Loaded>
      <Panel title="By provider key" flush>
        <SearchTable
          caption="Provider keys"
          noun="keys"
          rows={keys.data}
          isLoading={keys.isLoading}
          error={keys.isError ? { title: "Unable to load provider keys", detail: keys.error.message } : null}
          columns={columns}
          getRowId={(k) => k.id}
          searchText={(k) => `${k.provider} ${k.key_alias}`}
          empty={{ title: "No provider keys", detail: "Add one to send traffic." }}
        />
      </Panel>
    </section>
  );
}
