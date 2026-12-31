import { useQuery, type UseQueryResult } from "@tanstack/react-query";

import { apiClient } from "../../api/client";
import { useAuth } from "../../state/AuthContext";

/** A GET keyed by its path, so two panels asking for the same thing share one request. `null` asks for nothing. */
export function useApi<T>(path: string | null): UseQueryResult<T> {
  const { token } = useAuth();
  return useQuery<T>({
    queryKey: ["api", path, token],
    queryFn: () => apiClient.get<T>(path!, token!),
    enabled: Boolean(token) && path !== null,
  });
}
