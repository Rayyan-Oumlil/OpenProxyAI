import type { UseQueryResult } from "@tanstack/react-query";
import type { ReactNode } from "react";

import { ErrorState } from "../ErrorState";
import { LoadingState } from "../LoadingState";

/** Loading and failure look the same everywhere, and a failure never renders as empty or zero. */
export function Loaded<T>({ query, children }: { query: UseQueryResult<T>; children: (data: T) => ReactNode }) {
  if (query.isError) return <ErrorState title="Unable to load" detail={query.error instanceof Error ? query.error.message : "Unknown error"} />;
  if (query.data === undefined) return <LoadingState label="Loading…" />;
  return children(query.data);
}
