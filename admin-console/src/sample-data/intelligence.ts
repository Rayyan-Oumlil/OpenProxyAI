export type ReviewState = "waiting" | "approved" | "rejected" | "sent_back";

export interface ReviewItem {
  id: string;
  title: string;
  reason: string;
  score: number;
  question: string;
  answer: string;
  readers: string;
  checks: { label: string; passed: boolean | null }[];
  state: ReviewState;
  ticked: boolean;
}

export interface ReviewQueue {
  items: ReviewItem[];
  signals: { label: string; share: number }[];
}

export interface UserContext {
  person: string;
  team: string;
  style: string;
  tasks: string;
  languages: string;
  learned_from: number;
  sources: { label: string; on: boolean }[];
  example: { typed: string; asked: string; sent: string };
}

export interface QuestionInsights {
  judge_score: number;
  passing_score: number;
  topics: { topic: string; share: number }[];
}

const CHECKS: ReviewItem["checks"] = [
  { label: "Personal data removed", passed: true },
  { label: "Secrets removed", passed: true },
  { label: "Source recorded", passed: true },
  { label: "Accurate", passed: null },
  { label: "Useful to the business", passed: null },
  { label: "Safe for search", passed: true },
  { label: "Safe for training", passed: null },
];

const item = (id: string, title: string, reason: string, score: number, question: string, answer: string, readers: string): ReviewItem => ({
  id, title, reason, score, question, answer, readers, checks: CHECKS, state: "waiting", ticked: false,
});

export const REVIEW_QUEUE: ReviewQueue = {
  items: [
    item("water", "Explaining a water damage exclusion", "Copied, no follow-up question", 4.9, "Is slow water damage covered for [CUSTOMER]?", "Sudden leaks are covered. Slow seepage is excluded. See the claims manual, page 41.", "Claims and Support"),
    item("refund", "Refund letter for a late payment", "Marked as useful", 4.8, "Draft a refund letter for a late payment to [CUSTOMER].", "Dear [CUSTOMER], we have refunded the late fee on your last invoice.", "Support"),
    item("sql", "SQL for monthly loss ratio", "Code accepted and run", 4.7, "Write SQL for the monthly loss ratio.", "SELECT month, SUM(paid) / SUM(premium) FROM claims_monthly GROUP BY month;", "Risk analytics"),
    item("reopen", "Steps to reopen a claim", "Judge and person agree", 4.7, "How do I reopen a closed claim?", "Open the claim, choose Reopen, give the reason and attach the new evidence.", "Claims"),
  ],
  signals: [
    { label: "Copied the answer", share: 0.64 },
    { label: "No rephrasing", share: 0.58 },
    { label: "Accepted generated code", share: 0.31 },
    { label: "Asked for a person", share: 0.06 },
  ],
};

export const USER_CONTEXT: UserContext = {
  person: "Maya Singh",
  team: "Risk analytics",
  style: "Short, tables first",
  tasks: "SQL, risk memos",
  languages: "English and French",
  learned_from: 212,
  sources: ["Company knowledge", "Team knowledge", "Past approved answers", "Personal preferences", "Policies and procedures"].map((label) => ({ label, on: true })),
  example: {
    typed: "loss ratio query",
    asked: "Which book and which quarter?",
    sent: "Write SQL for the Q3 loss ratio of the western book, using the approved risk tables. Answer as a short table.",
  },
};

export const QUESTION_INSIGHTS: QuestionInsights = {
  judge_score: 4.2,
  passing_score: 4,
  topics: [
    { topic: "Claims and renewals", share: 0.41 },
    { topic: "Drafting replies", share: 0.27 },
    { topic: "Data analysis", share: 0.19 },
    { topic: "Policy wording", share: 0.13 },
  ],
};
