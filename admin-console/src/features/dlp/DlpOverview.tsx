import { Link } from "react-router-dom";

import type { AnalyticsResponse, PolicyAnalyticsResponse, PolicyConfigResponse } from "../../api/types";
import { usePeriod } from "../../components/screen/period";
import { PeriodPicker } from "../../components/screen/PeriodPicker";
import { StatStrip, type Stat } from "../../components/screen/StatStrip";
import { useApi } from "../../components/screen/useApi";
import { PageHeader } from "../../components/ui/PageHeader";
import { formatNumber } from "../../lib/utils";
import { RefusalReasons } from "../dashboard/RefusalReasons";
import { DLP_RULES_PATH, type DlpRule } from "./CustomRules";
import { LatestIncidents } from "./LatestIncidents";
import { contentRules } from "./rules";
import { TopPeople, type DlpActivity } from "./TopPeople";

export function DlpOverview() {
  const [period, setPeriod] = usePeriod();
  const activity = useApi<DlpActivity>(`/api/v1/dlp/overview?period_days=${period}`);
  const overview = useApi<AnalyticsResponse>(`/api/v1/analytics/overview?period_days=${period}`);
  const reasons = useApi<PolicyAnalyticsResponse>(`/api/v1/analytics/policy?period_days=${period}`);
  const policy = useApi<PolicyConfigResponse>("/api/v1/organizations/current/policy");

  const totals = overview.data?.overview;
  const figure = (value: number | undefined) => (value == null ? "—" : formatNumber(value));
  const own = useApi<DlpRule[]>(DLP_RULES_PATH);
  const rulesOn =
    policy.data && own.data && contentRules(policy.data).filter((rule) => rule.state !== "Off").length + own.data.filter((rule) => rule.enabled).length;
  const stats: Stat[] = [
    { label: "Stopped", value: figure(totals?.policy_blocked_requests), note: `In the last ${period} days`, to: "/logs?result=stopped" },
    { label: "Flagged", value: figure(totals?.policy_flagged_requests), note: "Sent, and logged for review", to: "/logs?result=flagged" },
    { label: "Masked before sending", value: figure(activity.data?.masked), note: `In the last ${period} days`, to: "/incidents" },
    { label: "Rules on", value: figure(rulesOn ?? undefined), to: "/rules" },
  ];

  return (
    <section className="page-wrap">
      <PageHeader
        title="Omni DLP"
        description="Keep sensitive data from leaving the company."
        actions={
          <>
            <PeriodPicker value={period} onChange={setPeriod} />
            <Link className="btn-link" to="/rules">
              Rules
            </Link>
            <Link className="btn-link btn-link--primary" to="/incidents">
              Review incidents
            </Link>
          </>
        }
      />
      <LatestIncidents />
      {overview.isError || policy.isError || activity.isError || own.isError ? <p role="alert">Some figures could not be loaded.</p> : null}
      <StatStrip stats={stats} />
      <div className="split">
        <RefusalReasons summary={reasons.data} failed={reasons.isError} blocked={totals?.policy_blocked_requests ?? 0} />
        {activity.data ? <TopPeople people={activity.data.top_people} /> : null}
      </div>
    </section>
  );
}
