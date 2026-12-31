import { Panel } from "../../components/screen/Panel";
import { SearchTable } from "../../components/screen/SearchTable";
import { useApi } from "../../components/screen/useApi";
import type { Column } from "../../components/ui/DataTable";
import { formatDateTime } from "../../lib/utils";

interface Rating {
  id: string;
  value: number;
  model: string | null;
  comment: string | null;
  created_at: string;
}

/** The most the scores API returns at once. */
const LIMIT = 500;

const COLUMNS: Column<Rating>[] = [
  { key: "when", header: "When", nowrap: true, cell: (r) => formatDateTime(r.created_at) },
  { key: "model", header: "Model", mono: true, cell: (r) => r.model ?? "—" },
  { key: "comment", header: "Comment", cell: (r) => r.comment ?? "—" },
];

export function LowestRatings({ since }: { since: string }) {
  const query = useApi<Rating[]>(`/api/v1/scores?score_name=thumbs&since=${since}&limit=${LIMIT}`);

  return (
    <Panel title="Rated unhelpful" flush>
      <SearchTable
        caption="Answers rated unhelpful"
        noun="ratings"
        rows={query.data?.filter((r) => r.value === 0)}
        isLoading={query.isLoading}
        error={query.isError ? { title: "Unable to load ratings", detail: query.error.message } : null}
        columns={COLUMNS}
        getRowId={(r) => r.id}
        searchText={(r) => `${r.model ?? ""} ${r.comment ?? ""}`}
        empty={{ title: "No unhelpful ratings", detail: "Nothing was rated unhelpful in this period." }}
      />
    </Panel>
  );
}
