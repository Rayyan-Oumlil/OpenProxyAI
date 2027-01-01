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
