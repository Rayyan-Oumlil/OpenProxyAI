import { useState, type ReactNode } from "react";

import { DataTable, type Column, type TableError, type TableMessage } from "../ui/DataTable";

interface SearchTableProps<T> {
  caption: string;
  /** What is being counted, in the plural: "apps", "keys". */
  noun: string;
  rows: T[] | undefined;
  columns: Column<T>[];
  getRowId: (row: T) => string;
  searchText: (row: T) => string;
  empty: TableMessage & { action?: ReactNode };
  isLoading?: boolean;
  error?: TableError | null;
  onRowClick?: (row: T) => void;
  getRowLabel?: (row: T) => string;
  expandedId?: string | null;
  renderExpanded?: (row: T) => ReactNode;
  pageSize?: number;
}

/** A table over rows already in the browser, with search and paging. */
export function SearchTable<T>({ rows, noun, searchText, empty, pageSize = 10, ...table }: SearchTableProps<T>) {
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(1);

  const needle = query.trim().toLowerCase();
  const found = rows?.filter((row) => !needle || searchText(row).toLowerCase().includes(needle));
  const total = found?.length ?? 0;
  const pages = Math.max(1, Math.ceil(total / pageSize));
  const current = Math.min(page, pages);
  const start = (current - 1) * pageSize;

  return (
    <div className="search-table">
      <input
        type="search"
        className="search-table__input"
        aria-label={`Search ${noun}`}
        placeholder={`Search ${noun}`}
        value={query}
        onChange={(event) => {
          setQuery(event.target.value);
          setPage(1);
        }}
      />
      <DataTable
        {...table}
        rows={found?.slice(start, start + pageSize)}
        empty={needle ? { title: "Nothing matches your search", detail: "Clear the search to see everything." } : empty}
        footer={
          total > 0 ? (
            <>
              <p>
                {start + 1}–{Math.min(start + pageSize, total)} of {total} {noun}
              </p>
              <div className="pager">
                <button type="button" className="btn-outline" aria-label="Previous page" disabled={current <= 1} onClick={() => setPage(current - 1)}>
                  Previous
                </button>
                <button type="button" className="btn-outline" aria-label="Next page" disabled={current >= pages} onClick={() => setPage(current + 1)}>
                  Next
                </button>
              </div>
            </>
          ) : null
        }
      />
    </div>
  );
}
