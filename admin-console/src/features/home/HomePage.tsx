import { Download } from "lucide-react";

import type { AnalyticsResponse, OrganizationResponse, PolicyConfigResponse, ProviderKeyResponse } from "../../api/types";
import { Loaded } from "../../components/screen/Loaded";
import { usePeriod } from "../../components/screen/period";
import { PeriodPicker } from "../../components/screen/PeriodPicker";
import { useApi } from "../../components/screen/useApi";
import { PageHeader } from "../../components/ui/PageHeader";
import { useAuth } from "../../state/AuthContext";
import { shiftDay } from "../dashboard/metrics";
import { useComplianceExport } from "../dashboard/useComplianceExport";
import { AttentionPanel } from "./AttentionPanel";
import { CheckpointPanel } from "./CheckpointPanel";
import { attentionItems, checkpoint } from "./homeData";
import { ProtectionPanel } from "./ProtectionPanel";

const overviewPath = (days: number) => `/api/v1/analytics/overview?period_days=${days}`;

export function HomePage() {
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";
  const [period, setPeriod] = usePeriod();
  const { isExporting, download } = useComplianceExport(period);

  const overview = useApi<AnalyticsResponse>(overviewPath(period));
  const org = useApi<OrganizationResponse>("/api/v1/organizations/current");
  const policy = useApi<PolicyConfigResponse>("/api/v1/organizations/current/policy");
  const keys = useApi<ProviderKeyResponse[]>(isAdmin ? "/api/v1/provider-keys" : null);

  const endIso = overview.data?.generated_at.slice(0, 10) ?? "";
  const budget = org.data?.budget_monthly_usd;
  // Asked for only when there is a budget to compare with: the window is the month so far.
  const month = useApi<AnalyticsResponse>(endIso && budget != null ? overviewPath(Number(endIso.slice(8, 10))) : null);

  const since = endIso ? shiftDay(endIso, -(period - 1)) : "";
  const items = attentionItems({
    overview: overview.data?.overview,
    keys: keys.data,
    budget,
    monthSpend: month.data?.overview.total_cost_usd,
    periodDays: period,
    nowMs: keys.dataUpdatedAt,
  }).map((item) => (item.to.startsWith("/logs") ? { ...item, to: `${item.to}&start_date=${since}` } : item));

  const unchecked = [
    ...(overview.isError ? ["Traffic"] : []),
    ...(keys.isError ? ["Provider keys"] : []),
    ...(org.isError || month.isError ? ["The company budget"] : []),
  ];
  const pending = overview.isLoading || org.isLoading || keys.isLoading || month.isLoading;

  return (
    <section className="page-wrap">
      <PageHeader
        title="Home"
        description="What happened across your company’s AI, and what needs you."
        actions={
          <>
            <PeriodPicker value={period} onChange={setPeriod} />
            <button type="button" className="btn-outline flex items-center gap-1.5" onClick={() => void download()} disabled={isExporting}>
              <Download size={14} aria-hidden="true" />
              {isExporting ? "Exporting…" : "Export compliance CSV"}
            </button>
          </>
        }
      />
      <AttentionPanel items={items} pending={pending} unchecked={unchecked} />
      <Loaded query={overview}>{(data) => <CheckpointPanel counts={checkpoint(data.overview)} since={since} periodDays={period} />}</Loaded>
      <ProtectionPanel policy={policy} budget={budget} />
    </section>
  );
}
