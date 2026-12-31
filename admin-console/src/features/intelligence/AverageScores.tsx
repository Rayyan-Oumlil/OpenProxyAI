import { EmptyState } from "../../components/EmptyState";
import { DataTable, type Column } from "../../components/ui/DataTable";
import { formatNumber } from "../../lib/utils";

export interface ScoreGroup {
  group: string;
  count: number;
  mean: number;
  min: number;
  max: number;
}

const COLUMNS: Column<ScoreGroup>[] = [
  { key: "name", header: "Score", cell: (s) => s.group },
  { key: "count", header: "Ratings", align: "right", mono: true, cell: (s) => formatNumber(s.count) },
  { key: "mean", header: "Average", align: "right", mono: true, cell: (s) => s.mean.toFixed(2) },
];

export function AverageScores({ groups }: { groups: ScoreGroup[] }) {
  if (groups.length === 0) return <EmptyState title="No scores yet" detail="Rate answers or run an evaluator." />;
  return <DataTable caption="Average scores" columns={COLUMNS} rows={groups} getRowId={(s) => s.group} empty={{ title: "No scores yet", detail: "" }} />;
}
