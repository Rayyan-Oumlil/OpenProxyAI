export interface LoginExample {
  prompt: string;
  found: string;
  state: string;
  tone: "err" | "ok" | "warn";
}

export const LOGIN_EXAMPLES: LoginExample[] = [
  { prompt: "Summarize the claim for a policyholder", found: "Social Security number found", state: "Stopped", tone: "err" },
  { prompt: "Draft a reply to a customer", found: "Nothing sensitive found", state: "Allowed", tone: "ok" },
  { prompt: "Rewrite this internal memo", found: "Flagged for review", state: "Flagged", tone: "warn" },
];
