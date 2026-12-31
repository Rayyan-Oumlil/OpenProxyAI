import { Link } from "react-router-dom";
import { toast } from "sonner";

import type { Dataset } from "../../api/evaluationTypes";
import type { Page, RequestLogItem } from "../../api/types";
import { Panel } from "../../components/screen/Panel";
import { useApi } from "../../components/screen/useApi";
import { PageHeader } from "../../components/ui/PageHeader";
import { formatNumber } from "../../lib/utils";
import { showSamples } from "../../samples";
import { SILVER_STAGE, SYNTHETIC_BATCH } from "../../sample-data/foundry";
import { useSample } from "../../sample-data/useSample";
import { GoldDatasets } from "./GoldDatasets";

interface Stage {
  title: string;
  text: string;
  value: string;
  to: string;
  open: string;
}

function StagePanel({ title, text, value, to, open }: Stage) {
  return (
    <Panel title={title}>
      <div className="stack">
        <strong className="stat__value">{value}</strong>
        <p className="trace-note">{text}</p>
        <div className="row-actions">
          <Link className="btn-link" to={to}>
            {open}
          </Link>
        </div>
      </div>
    </Panel>
  );
}

export function FoundryOverview() {
  const logs = useApi<Page<RequestLogItem>>("/api/v1/analytics/logs?page=1&page_size=1");
  const datasets = useApi<Dataset[]>("/api/v1/datasets");
  const items = datasets.data?.reduce((sum, d) => sum + d.item_count, 0);
  const figure = (value: number | undefined) => (value == null ? "—" : formatNumber(value));
  const [silver, updateSilver] = useSample("silver-stage", SILVER_STAGE);
  const generate = () => {
    updateSilver((now) => ({ ...now, records: now.records + SYNTHETIC_BATCH }));
    toast.success(`${SYNTHETIC_BATCH} synthetic records added to Silver.`);
  };

  return (
    <section className="page-wrap">
      <PageHeader
        title="Knowledge Foundry"
        description="Raw conversations become approved company knowledge."
        actions={
          showSamples() ? (
            <>
              <button type="button" className="btn-outline" onClick={generate}>
                Generate synthetic data
              </button>
              <Link className="btn-link btn-link--primary" to="/approvals">
                Approvals
              </Link>
            </>
          ) : undefined
        }
      />
      <div className="card-grid">
        <StagePanel title="Bronze: raw" value={figure(logs.data?.total)} text="Request records. Prompt and answer text is kept only when payload capture is on." to="/logs" open="Open request logs" />
        {showSamples() ? (
          <StagePanel title="Silver: cleaned" value={formatNumber(silver.records)} text="Personal data and secrets removed, duplicates and failures dropped, question and answer pairs made." to="/review-queue" open="Open review queue" />
        ) : null}
        <StagePanel title="Gold: approved" value={figure(items)} text="Items in your datasets. They feed tests." to="/datasets" open="Open datasets" />
      </div>
      {logs.isError ? <p role="alert">Unable to count request records.</p> : null}
      <GoldDatasets query={datasets} />
    </section>
  );
}
