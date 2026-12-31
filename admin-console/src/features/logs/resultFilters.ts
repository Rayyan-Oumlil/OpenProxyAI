interface ResultFilter {
  status?: "success" | "error";
  policyAction?: "allow" | "log_only" | "block";
}

/** The four outcomes of the Home checkpoint, as the filters the logs API understands. */
const RESULTS: Record<string, ResultFilter> = {
  passed: { status: "success", policyAction: "allow" },
  flagged: { policyAction: "log_only" },
  stopped: { policyAction: "block" },
  // Without the policy filter this would also list what the policy stopped.
  failed: { status: "error", policyAction: "allow" },
};

export const resultFilters = (result: string | null): ResultFilter | undefined => (result ? RESULTS[result] : undefined);
