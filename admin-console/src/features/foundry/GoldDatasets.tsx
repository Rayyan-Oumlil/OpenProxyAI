import type { UseQueryResult } from "@tanstack/react-query";
import { Link } from "react-router-dom";

import type { Dataset } from "../../api/evaluationTypes";
import { Panel } from "../../components/screen/Panel";
import { SearchTable } from "../../components/screen/SearchTable";
import type { Column } from "../../components/ui/DataTable";
import { formatDateTime, formatNumber } from "../../lib/utils";

const COLUMNS: Column<Dataset>[] = [
  { key: "name", header: "Dataset", cell: (d) => <Link to="/datasets">{d.name}</Link> },
  { key: "what", header: "What it holds", cell: (d) => d.description ?? "—" },
  { key: "items", header: "Items", align: "right", mono: true, cell: (d) => formatNumber(d.item_count) },
  { key: "created", header: "Created", nowrap: true, cell: (d) => formatDateTime(d.created_at) },
];

export function GoldDatasets({ query }: { query: UseQueryResult<Dataset[]> }) {
  return (
    <Panel title="Gold datasets" flush>
      <SearchTable
        caption="Gold datasets"
        noun="datasets"
        rows={query.data}
        isLoading={query.isLoading}
        error={query.isError ? { title: "Unable to load datasets", detail: query.error.message } : null}
        columns={COLUMNS}
        getRowId={(d) => d.id}
        searchText={(d) => `${d.name} ${d.description ?? ""}`}
        empty={{ title: "No datasets yet", detail: "Create one from the Datasets page." }}
      />
    </Panel>
  );
}
