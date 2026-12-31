import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback } from "react";

export type Update<T> = (change: (now: T) => T) => void;

/**
 * Reads through the query cache, as the real call will: swap `queryFn` for the request and `update` for a mutation.
 * Changes last until the page is reloaded. `initial` must be a module constant.
 */
export function useSample<T>(key: string, initial: T): [T, Update<T>] {
  const client = useQueryClient();
  const { data } = useQuery({ queryKey: ["sample-data", key], queryFn: () => initial, initialData: initial, staleTime: Infinity, gcTime: Infinity });
  const update = useCallback<Update<T>>((change) => client.setQueryData<T>(["sample-data", key], (now) => change(now ?? initial)), [client, key, initial]);
  return [data ?? initial, update];
}

export const newId = (prefix: string): string => `${prefix}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`;
