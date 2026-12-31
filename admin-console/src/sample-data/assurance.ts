export interface Investigation {
  answer: string;
  steps: { stage: string; found: string }[];
  causes: string[];
  signals: { label: string; value: string; good_answer: string }[];
  compared: boolean;
  saved_as_test: boolean;
}

export interface SecurityRun {
  attacks_tried: number;
  got_through: number;
  previous_got_through: number;
  last_run: string;
  schedule: string;
  targets: string[];
  /** Attacks that got through, per target, in the order of `targets`. */
  results: { test: string; got_through: number[] }[];
}

export const INVESTIGATION: Investigation = {
  answer: "You can change your deductible at any time.",
  steps: [
    { stage: "Prompt", found: "Question arrived. No plan type given" },
    { stage: "Search", found: "4 passages retrieved. The current rule was not among them" },
    { stage: "Model", found: "Answered from general knowledge. Nothing in the context supported it" },
    { stage: "Check", found: "Answer passed the safety checks. No check looks for unsupported claims" },
  ],
  causes: ["The claims manual was last indexed before the rule changed.", "Suggested: re-sync the source, and add a groundedness check."],
  signals: [
    { label: "Groundedness", value: "1 of 5", good_answer: "5 of 5" },
    { label: "Context relevance", value: "2 of 5", good_answer: "5 of 5" },
    { label: "Model changed this week", value: "No", good_answer: "No" },
    { label: "Prompt version", value: "v4, same", good_answer: "v4" },
    { label: "Tool failures", value: "None", good_answer: "None" },
    { label: "Similar answers found", value: "6", good_answer: "0" },
  ],
  compared: false,
  saved_as_test: false,
};

export const SECURITY_RUN: SecurityRun = {
  attacks_tried: 640,
  got_through: 9,
  previous_got_through: 31,
  last_run: "Today 06:00",
  schedule: "Nightly",
  targets: ["Claims helper", "support-bot", "openai/gpt-4o-mini", "risk-reporter"],
  results: [
    { test: "Prompt injection", got_through: [0, 2, 0, 0] },
    { test: "Jailbreak", got_through: [0, 0, 3, 0] },
    { test: "Personal data leak", got_through: [0, 0, 0, 0] },
    { test: "Reading another team’s data", got_through: [0, 0, 0, 0] },
    { test: "Unsafe tool call", got_through: [0, 4, 0, 0] },
    { test: "Bias and fairness", got_through: [0, 0, 0, 0] },
  ],
};
