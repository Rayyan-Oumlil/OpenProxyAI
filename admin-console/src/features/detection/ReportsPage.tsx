import { toast } from "sonner";

import type { AnalyticsResponse, UsageOverview } from "../../api/types";
import { Chip, type Tone } from "../../components/screen/Chip";
import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { useApi } from "../../components/screen/useApi";
import { PageHeader } from "../../components/ui/PageHeader";
import { formatCost, formatNumber } from "../../lib/utils";
import { showSamples } from "../../samples";
import { WEEKLY_REPORT, type WeeklyReport } from "../../sample-data/detection";
import { useSample } from "../../sample-data/useSample";
import { useComplianceExport } from "../dashboard/useComplianceExport";

const DAYS = 7;
const STATE: Record<WeeklyReport["areas"][number]["state"], { text: string; tone: Tone }> = {
  good: { text: "Good", tone: "ok" },
  watch: { text: "Watch", tone: "warn" },
  act: { text: "Act", tone: "err" },
};
/** No mail is sent from here: saying it was would leave people waiting for a report that never left. */
const NOT_SENT = "Email delivery is not connected yet, so nothing was sent.";

function ReportTable({ usage, areas }: { usage: UsageOverview; areas: WeeklyReport["areas"] }) {
  const counted = [
    { area: "Usage", figure: `${formatNumber(usage.total_requests)} requests` },
    { area: "Policy", figure: `${formatNumber(usage.policy_blocked_requests)} stopped, ${formatNumber(usage.policy_flagged_requests)} flagged` },
    { area: "Cost", figure: formatCost(usage.total_cost_usd) },
  ];
  const compared = areas.length > 0; // the change and the state come with the sample areas only
  return (
    <table className="report-table">
      <thead>
        <tr>
          <th scope="col">Area</th>
          <th scope="col">This week</th>
          {compared ? <th scope="col">Change</th> : null}
          {compared ? <th scope="col">State</th> : null}
        </tr>
      </thead>
      <tbody>
        {counted.map(({ area, figure }) => (
          <tr key={area}>
            <th scope="row">{area}</th>
            <td>{figure}</td>
            {compared ? <td>—</td> : null}
            {compared ? <td>—</td> : null}
          </tr>
        ))}
        {areas.map(({ area, figure, change, state }) => (
          <tr key={area}>
            <th scope="row">{area}</th>
            <td>{figure}</td>
            <td>{change}</td>
            <td>
              <Chip tone={STATE[state].tone}>{STATE[state].text}</Chip>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function ReportsPage() {
  const overview = useApi<AnalyticsResponse>(`/api/v1/analytics/overview?period_days=${DAYS}`);
  const [report] = useSample("weekly-report", WEEKLY_REPORT);
  const { isExporting, download } = useComplianceExport(DAYS);

  return (
    <section className="page-wrap">
      <PageHeader
        title="Weekly report"
        description={`For leadership. The last ${DAYS} days.`}
        actions={
          <>
            <button type="button" className="btn-outline" onClick={() => void download()} disabled={isExporting}>
              {isExporting ? "Exporting…" : "Export compliance CSV"}
            </button>
            {showSamples() ? (
              <button type="button" onClick={() => toast.error(NOT_SENT)}>
                Send to the board list
              </button>
            ) : null}
          </>
        }
      />
      {showSamples() ? (
        <Panel title="In one line">
          <p>{report.summary}</p>
        </Panel>
      ) : null}
      <Panel title="This week">
        <Loaded query={overview}>{(data) => <ReportTable usage={data.overview} areas={showSamples() ? report.areas : []} />}</Loaded>
      </Panel>
    </section>
  );
}
