import { useQuery } from "@tanstack/react-query";

import { apiClient } from "../../api/client";
import { useAuth } from "../../state/AuthContext";

const LABELS: Record<string, string> = {
  enforce: "Enforcing policy",
  log_only: "Recording only",
  off: "Policy off",
};

/** What the gateway does when a request breaks a rule, so nobody assumes it blocks when it only records. */
export function EnforcementChip() {
  const { token } = useAuth();
  const { data } = useQuery({
    queryKey: ["policy", "current", token],
    queryFn: () => apiClient.get<{ enforcement_mode: string }>("/api/v1/organizations/current/policy", token!),
    enabled: Boolean(token),
    retry: false,
  });
  const mode = data?.enforcement_mode;
  if (!mode || !LABELS[mode]) return null;
  return (
    <span className="enforcement-chip" data-mode={mode}>
      {LABELS[mode]}
    </span>
  );
}
