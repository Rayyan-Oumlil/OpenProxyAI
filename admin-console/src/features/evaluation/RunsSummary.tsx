import type { EvalRun } from "../../api/evaluationTypes";
import { StatStrip, type Stat } from "../../components/screen/StatStrip";
import { formatNumber, formatPercent } from "../../lib/utils";

export function RunsSummary({ runs }: { runs: EvalRun[] | undefined }) {
  // With one run the summary would only repeat its row.
  if (!runs || runs.length < 2) return null;
  const rated = runs.filter((r) => r.pass_rate != null);
  const best = rated.reduce<EvalRun | null>((top, run) => (!top || run.pass_rate! > top.pass_rate! ? run : top), null);
  const stats: Stat[] = [
    { label: "Runs", value: formatNumber(runs.length), note: `${formatNumber(runs.filter((r) => r.status === "completed").length)} completed` },
    { label: "Best pass rate", value: best ? formatPercent(best.pass_rate!, 0) : "—", note: best?.candidate_model },
  ];
  return <StatStrip stats={stats} />;
}
