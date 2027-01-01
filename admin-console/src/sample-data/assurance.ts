export interface Investigation {
  answer: string;
  steps: { stage: string; found: string }[];
  causes: string[];
  signals: { label: string; value: string; good_answer: string }[];
  compared: boolean;
  saved_as_test: boolean;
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

