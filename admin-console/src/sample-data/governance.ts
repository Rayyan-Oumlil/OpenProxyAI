export type Risk = "low" | "medium" | "high";

export interface AiApp {
  id: string;
  name: string;
  seen_through: string;
  people: number;
  agents: number;
  personal_accounts: number;
  risk: Risk;
  status: "approved" | "not_approved" | "in_review";
}

export interface AiAppsSummary {
  apps_found: number;
  not_approved: number;
  personal_accounts: number;
  people_covered: number;
  people_total: number;
  apps: AiApp[];
}

export interface AccessRule {
  id: string;
  subject: string;
  who: string;
  action: string;
  on_insist: string;
}

export interface AccessRules {
  rules: AccessRule[];
  repeat_violations: { after: string; then: string }[];
}

const app = (id: string, name: string, seen_through: string, people: number, personal_accounts: number, risk: Risk, status: AiApp["status"]): AiApp => ({
  id, name, seen_through, people, agents: 0, personal_accounts, risk, status,
});

export const AI_APPS: AiAppsSummary = {
  apps_found: 14,
  not_approved: 5,
  personal_accounts: 9,
  people_covered: 38,
  people_total: 42,
  apps: [
    app("chatgpt", "ChatGPT", "Browser, desktop", 31, 6, "medium", "approved"),
    app("copilot", "GitHub Copilot", "VS Code", 12, 0, "low", "approved"),
    app("claude", "Claude", "Browser", 11, 0, "low", "approved"),
    app("pdf", "An unknown PDF summarizer", "Browser", 7, 7, "high", "not_approved"),
    app("notes", "Meeting note taker", "Browser", 4, 3, "high", "in_review"),
    { ...app("support", "Support assistant", "API key", 0, 0, "low", "approved"), agents: 1 },
  ],
};

export const ACCESS_RULES: AccessRules = {
  rules: [
    { id: "r1", subject: "Approved apps", who: "Everyone", action: "Allow", on_insist: "Rules on content still apply" },
    { id: "r2", subject: "Unknown AI apps", who: "Everyone", action: "Warn", on_insist: "Point to the approved chat" },
    { id: "r3", subject: "Personal accounts", who: "Everyone", action: "Ask for a reason", on_insist: "Recorded for review" },
    { id: "r4", subject: "Meeting note takers", who: "Everyone", action: "Block", on_insist: "Request approval" },
    { id: "r5", subject: "Coding assistants", who: "Engineering", action: "Audit", on_insist: "Recorded only" },
  ],
  repeat_violations: [
    { after: "After 3 blocked actions in 1 hour", then: "Quarantine the browser session for 30 minutes" },
    { after: "After 5 in one day", then: "Tell Security and open a case" },
  ],
};
