import { useQuery } from "@tanstack/react-query";
import { useCallback } from "react";

import { apiClient } from "../../api/client";
import type { OrganizationResponse } from "../../api/types";
import { useAuth } from "../../state/AuthContext";

/**
 * Which modules the organization can use. Everything counts as available until the API says otherwise,
 * so a slow, failed or older API never hides pages: the server is what enforces access.
 */
export function useModules(): { has: (moduleKey: string) => boolean } {
  const { token } = useAuth();
  const { data } = useQuery({
    queryKey: ["organization", "current", token],
    queryFn: () => apiClient.get<OrganizationResponse>("/api/v1/organizations/current", token!),
    enabled: Boolean(token),
  });
  const modules = data?.modules;
  const has = useCallback((moduleKey: string) => !modules || modules.includes(moduleKey), [modules]);
  return { has };
}
