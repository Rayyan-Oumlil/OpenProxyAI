import { Link } from "react-router-dom";

import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { usePeriod } from "../../components/screen/period";
import { PeriodPicker } from "../../components/screen/PeriodPicker";
import { StatStrip, type Stat } from "../../components/screen/StatStrip";
import { TrendBars } from "../../components/screen/TrendBars";
import { shortDay } from "../../components/screen/format";
import { useApi } from "../../components/screen/useApi";
import { PageHeader } from "../../components/ui/PageHeader";
import { formatNumber, formatPercent } from "../../lib/utils";
import { showSamples } from "../../samples";
import { QUESTION_INSIGHTS, type QuestionInsights } from "../../sample-data/intelligence";
import { useSample } from "../../sample-data/useSample";
import { AverageScores, type ScoreGroup } from "./AverageScores";
import { LowestRatings } from "./LowestRatings";
import { TopicsPanel } from "./TopicsPanel";

const DAY_MS = 86_400_000;
type Summary = { groups: ScoreGroup[] };

/** Whole days, so the address (and the cache) stays the same all day. */
const since = (days: number) => `${new Date(Date.now() - days * DAY_MS).toISOString().slice(0, 10)}T00:00:00Z`;

const inDateOrder = (groups: ScoreGroup[]) => [...groups].sort((a, b) => a.group.localeCompare(b.group));

function stats(groups: ScoreGroup[], insights: QuestionInsights, toReview: number | undefined): Stat[] {
  const thumbs = groups.find((g) => g.group === "thumbs");
  return [
    { label: "Rated helpful", value: thumbs ? formatPercent(thumbs.mean, 0) : "—", note: thumbs ? `${formatNumber(thumbs.count)} ratings` : "No ratings yet", to: "/scores" },
    { label: "Scores recorded", value: formatNumber(groups.reduce((sum, g) => sum + g.count, 0)), to: "/scores" },
    // The queue is read 100 at a time, so a full page means "at least".
    { label: "Answers to review", value: toReview === undefined ? "—" : `${formatNumber(toReview)}${toReview === 100 ? "+" : ""}`, to: "/review-queue" },
    ...(showSamples() ? [{ label: "Judge score", value: `${insights.judge_score} of 5`, note: `Passing is ${insights.passing_score}`, to: "/scores" }] : []),
  ];
}

export function IntelligenceOverview() {
  const [period, setPeriod] = usePeriod();
  const [insights] = useSample("question-insights", QUESTION_INSIGHTS);
  const toReview = useApi<unknown[]>("/api/v1/review-queue?limit=100").data?.length;
  const from = since(period);
  const byName = useApi<Summary>(`/api/v1/scores/summary?group_by=score_name&since=${from}`);
  const byDay = useApi<Summary>(`/api/v1/scores/summary?group_by=day&score_name=thumbs&since=${from}`);

  return (
    <section className="page-wrap">
      <PageHeader
        title="Conversation Intelligence"
        description="How good the answers are, and what people ask about."
        actions={
          <>
            <PeriodPicker value={period} onChange={setPeriod} />
            <Link className="btn-link btn-link--primary" to="/evaluators">
              Manage evaluators
            </Link>
          </>
        }
      />
      <Loaded query={byName}>{({ groups }) => <StatStrip stats={stats(groups, insights, toReview)} />}</Loaded>
      <div className="split">
        <Panel title="Share rated helpful, per day">
          <Loaded query={byDay}>
            {({ groups }) => <TrendBars name="Share rated helpful per day" format={(v) => formatPercent(v, 0)} points={inDateOrder(groups).map((g) => ({ label: shortDay(g.group), value: g.mean }))} />}
          </Loaded>
        </Panel>
        {showSamples() ? <TopicsPanel topics={insights.topics} /> : null}
      </div>
      <Panel title="Average scores" flush>
        <Loaded query={byName}>{({ groups }) => <AverageScores groups={groups} />}</Loaded>
      </Panel>
      <LowestRatings since={from} />
    </section>
  );
}
