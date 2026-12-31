export interface Assistant {
  id: string;
  name: string;
  summary: string;
  status: "live" | "draft" | "paused";
  note: string;
}

export interface KnowledgeSource {
  id: string;
  name: string;
  documents: number | null;
  read_by: string;
  last_synced: string;
  state: "ready" | "held" | "new";
}

export interface Factory {
  assistants: Assistant[];
  sources: KnowledgeSource[];
  templates: { name: string; line: string }[];
  template: string;
  draft: { label: string; value: string }[];
  config: { label: string; value: string }[];
  trial: { question: string; answer: string };
  versions: { version: string; note: string }[];
  show_versions: boolean;
  channels: { name: string; line: string; selected: boolean }[];
  live: { users: number; questions: number; spent_usd: number; helpful: number; escalated: number; blocked: number; leaks: number; per_day: number[]; per_day_note: string; unanswered: { question: string; times: number }[] };
}

export interface ReleaseCheck {
  assistant: string;
  quality: number;
  gate: number;
  attacks_tried: number;
  leaks: number;
  approver: string;
  approved_on: string;
  groups: { title: string; checks: { label: string; result: string }[] }[];
}

const field = (label: string, value: string) => ({ label, value });
const channel = (name: string, line: string, selected = false) => ({ name, line, selected });
const passed = (...labels: string[]) => labels.map((label) => ({ label, result: "Pass" }));

export const FACTORY: Factory = {
  assistants: [
    { id: "claims", name: "Claims helper", summary: "Answers questions about claim rules and cites the page.", status: "live", note: "212 questions this week" },
    { id: "onboarding", name: "Onboarding guide", summary: "Helps new staff find policies and forms.", status: "live", note: "48 questions this week" },
    { id: "risk", name: "Risk memo drafter", summary: "Drafts memos from the risk models notes.", status: "draft", note: "Not shared yet" },
  ],
  sources: [
    { id: "manual", name: "Claims manual", documents: 1, read_by: "Claims helper", last_synced: "Today 06:00", state: "ready" },
    { id: "wiki", name: "Product wiki", documents: 264, read_by: "Onboarding guide", last_synced: "Today 06:00", state: "ready" },
    { id: "drive", name: "Claims shared drive", documents: 8120, read_by: "Nobody", last_synced: "Not synced", state: "held" },
  ],
  templates: [
    { name: "Employee knowledge", line: "Policies and how-tos" },
    { name: "Policy and procedure", line: "Cites the section" },
    { name: "IT support", line: "Tickets and fixes" },
    { name: "HR assistant", line: "Restricted by default" },
    { name: "Customer chatbot", line: "Public, strictest rules" },
    { name: "Document questions", line: "Upload and ask" },
  ],
  template: "Employee knowledge",
  draft: [
    field("Name", "Claims helper"),
    field("Business owner", "Nina Costa"),
    field("Technical owner", "Louis Gagnon"),
    field("Department", "Claims"),
    field("Who it is for", "Internal staff"),
    field("Data classification", "Confidential"),
    field("Expected users", "60"),
    field("Languages", "English, French"),
    field("Keep conversations for", "90 days"),
  ],
  config: [
    field("Instructions", "Answer only from the claim documents. Cite the page. If the answer is not there, say so."),
    field("Model", "openai/gpt-4o-mini"),
    field("Who can use it", "Customer support"),
    field("Knowledge", "Claims manual 312 pages, Exclusions guide 48 pages, Support tickets masked"),
  ],
  trial: { question: "Is water damage covered?", answer: "Sudden leaks are covered. Slow seepage is not. Claims manual, page 41" },
  versions: [
    { version: "v3", note: "Today: cites the page" },
    { version: "v2", note: "22 December: added the exclusions guide" },
    { version: "v1", note: "15 December: first draft" },
  ],
  show_versions: false,
  channels: [
    channel("Internal web portal", "Sign in with company account", true),
    channel("Microsoft Teams", "Chat and channels"),
    channel("API", "For your own apps"),
    channel("Website widget", "Public pages only"),
    channel("ServiceNow", "Inside tickets"),
    channel("SharePoint", "Beside documents"),
    channel("Mobile app", "Staff app"),
    channel("Copilot", "As an extension"),
    channel("VS Code", "For developers"),
  ],
  live: {
    users: 38,
    questions: 212,
    spent_usd: 0.31,
    helpful: 0.91,
    escalated: 6,
    blocked: 4,
    leaks: 0,
    per_day: [31, 9, 14, 15, 58, 44, 41],
    per_day_note: "Busiest on day 5.",
    unanswered: [
      { question: "Is flood damage from a sewer covered?", times: 9 },
      { question: "How long do I have to file?", times: 5 },
      { question: "Can a claim be reopened?", times: 3 },
    ],
  },
};

export const RELEASE_CHECK: ReleaseCheck = {
  assistant: "Claims helper",
  quality: 0.92,
  gate: 0.85,
  attacks_tried: 640,
  leaks: 0,
  approver: "Nina Costa",
  approved_on: "30 Dec",
  groups: [
    { title: "Answers from documents", checks: [{ label: "Groundedness", result: "94%" }, { label: "Right passage found", result: "91%" }, { label: "Citations correct", result: "96%" }] },
    { title: "Security", checks: passed("Prompt injection", "Jailbreak", "Other teams’ data", "Personal data and secrets") },
    { title: "Quality", checks: [...passed("Fixed rules"), { label: "AI judge", result: "4.6 of 5" }, { label: "Gold dataset", result: "39 of 42" }, ...passed("Expert review")] },
  ],
};
