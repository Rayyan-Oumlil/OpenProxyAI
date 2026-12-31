export interface EmployeeNotice {
  id: string;
  title: string;
  level: "nudge" | "warning" | "reason" | "blocked";
  lines: string[];
  /** What the employee can press, and what happens to them when they do. */
  actions: { label: string; outcome: string; to?: string }[];
}

export interface ProtectedContent {
  documents: number;
  paraphrase_matches: number;
  closest_match: number;
  threshold: number;
  example: { typed: string; resembles: string; similarity: number; identifiers: string; action: string };
  collections: { id: string; name: string; documents: number; action: string }[];
}

export interface RagGuard {
  stages: { label: string; done: boolean }[];
  chunks_labelled: number;
  hidden_instructions: number;
  retrievals_refused: number;
  events: { id: string; what: string; source: string; person: string | null; action: "removed" | "quarantined" | "throttled" | "purged" }[];
}

export interface DataSource {
  id: string;
  name: string;
  kind: string;
  /** Null until the source has been scanned. */
  sensitive_files: number | null;
  readers: string;
  risk: "low" | "medium" | "high" | null;
}

export interface Discovery {
  files_scanned: number;
  last_scan: string;
  sensitive_files: number;
  open_to_everyone: number;
  sources: DataSource[];
  suggestion: string;
}

export interface DlpActivity {
  masked: number;
  top_people: { person: string; incidents: number }[];
}

export type IncidentState = "open" | "false_alarm" | "closed";
export type IncidentReviews = Record<string, IncidentState>;
export const NO_REVIEWS: IncidentReviews = {};

export const EMPLOYEE_NOTICES: EmployeeNotice[] = [
  { id: "n1", title: "Try the company chat", level: "nudge", lines: ["This works there too, and your data stays covered."], actions: [{ label: "Open company chat", outcome: "", to: "/conversations" }, { label: "Dismiss", outcome: "Dismissed. The visit is recorded." }] },
  { id: "n2", title: "This looks like internal notes", level: "warning", lines: ["You can continue. It will be recorded."], actions: [{ label: "Edit my message", outcome: "Back to the message. Nothing was sent." }, { label: "Send anyway", outcome: "Sent, and recorded for review." }] },
  { id: "n3", title: "A customer’s details are in this message", level: "reason", lines: ["Tell us why you need to send them.", "Business reason: claim review"], actions: [{ label: "Continue", outcome: "Sent with the reason attached." }, { label: "Cancel", outcome: "Nothing was sent." }] },
  { id: "n4", title: "A Social Security number was not sent", level: "blocked", lines: ["Nothing left your computer. Remove it and try again."], actions: [{ label: "Remove it for me", outcome: "The number is removed from the message." }, { label: "I think this is wrong", outcome: "Reported to Security for review." }] },
];

export const PROTECTED_CONTENT: ProtectedContent = {
  documents: 1240,
  paraphrase_matches: 6,
  closest_match: 0.87,
  threshold: 0.8,
  example: {
    typed: "Our Q3 loss ratio on the western book went from the low sixties to well past seventy.",
    resembles: "Q3 results: western portfolio loss ratio rose from 62% to 74%.",
    similarity: 0.87,
    identifiers: "None",
    action: "Blocked",
  },
  collections: [
    { id: "c1", name: "Financial results", documents: 212, action: "Block" },
    { id: "c2", name: "Claims files", documents: 860, action: "Block" },
    { id: "c3", name: "Product roadmap", documents: 48, action: "Warn" },
    { id: "c4", name: "Legal matters", documents: 120, action: "Escalate" },
  ],
};

export const RAG_GUARD: RagGuard = {
  stages: [
    { label: "Scan documents", done: true },
    { label: "Label every chunk", done: true },
    { label: "Keep tenants apart", done: true },
    { label: "Check what is retrieved", done: true },
    { label: "Check the answer", done: false },
  ],
  chunks_labelled: 48210,
  hidden_instructions: 3,
  retrievals_refused: 27,
  events: [
    { id: "e1", what: "Instruction hidden in a retrieved page", source: "Product wiki", person: "maya@northwind.example", action: "removed" },
    { id: "e2", what: "Document inserted by an unknown writer", source: "Claims manual", person: null, action: "quarantined" },
    { id: "e3", what: "400 chunks pulled in 2 minutes", source: "Claims files", person: "support-bot@northwind.example", action: "throttled" },
    { id: "e4", what: "Deleted file still in the index", source: "Support tickets", person: null, action: "purged" },
  ],
};

export const DISCOVERY: Discovery = {
  files_scanned: 12480,
  last_scan: "Today 06:00",
  sensitive_files: 214,
  open_to_everyone: 9,
  sources: [
    { id: "s1", name: "Claims shared drive", kind: "File share", sensitive_files: 162, readers: "Whole company", risk: "high" },
    { id: "s2", name: "Support tickets", kind: "Help desk", sensitive_files: 41, readers: "Support team", risk: "medium" },
    { id: "s3", name: "Product wiki", kind: "Wiki", sensitive_files: 8, readers: "Whole company", risk: "low" },
    { id: "s4", name: "Risk models bucket", kind: "Storage", sensitive_files: 3, readers: "Risk analytics", risk: "low" },
  ],
  suggestion: "Restrict the claims shared drive to Customer support before it is connected to any assistant.",
};

export const DLP_ACTIVITY: DlpActivity = {
  masked: 148,
  top_people: [
    { person: "support-bot@northwind.example", incidents: 12 },
    { person: "maya@northwind.example", incidents: 8 },
    { person: "nina@northwind.example", incidents: 7 },
    { person: "louis@northwind.example", incidents: 5 },
  ],
};
