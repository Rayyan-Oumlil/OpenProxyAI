import { useMutation, useQueryClient } from "@tanstack/react-query";

import { apiClient } from "../../api/client";
import { useAuth } from "../../state/AuthContext";

type Change = { method: "post" | "put" | "patch"; path: string; body: unknown } | { method: "delete"; path: string };

/** One change to the server, after which the lists are read again. */
export function useSend() {
  const { token } = useAuth();
  const client = useQueryClient();
  return useMutation({
    mutationFn: (change: Change): Promise<unknown> =>
      change.method === "delete" ? apiClient.del(change.path, token!) : apiClient[change.method](change.path, change.body, token!),
    onSuccess: () => client.invalidateQueries({ queryKey: ["api"] }),
  });
}
