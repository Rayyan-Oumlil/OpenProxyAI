export interface EmployeeNotice {
  id: string;
  title: string;
  level: "nudge" | "warning" | "reason" | "blocked";
  lines: string[];
  /** What the employee can press, and what happens to them when they do. */
  actions: { label: string; outcome: string; to?: string }[];
}

export const EMPLOYEE_NOTICES: EmployeeNotice[] = [
  { id: "n1", title: "Try the company chat", level: "nudge", lines: ["This works there too, and your data stays covered."], actions: [{ label: "Open company chat", outcome: "", to: "/conversations" }, { label: "Dismiss", outcome: "Dismissed. The visit is recorded." }] },
  { id: "n2", title: "This looks like internal notes", level: "warning", lines: ["You can continue. It will be recorded."], actions: [{ label: "Edit my message", outcome: "Back to the message. Nothing was sent." }, { label: "Send anyway", outcome: "Sent, and recorded for review." }] },
  { id: "n3", title: "A customer’s details are in this message", level: "reason", lines: ["Tell us why you need to send them.", "Business reason: claim review"], actions: [{ label: "Continue", outcome: "Sent with the reason attached." }, { label: "Cancel", outcome: "Nothing was sent." }] },
  { id: "n4", title: "A Social Security number was not sent", level: "blocked", lines: ["Nothing left your computer. Remove it and try again."], actions: [{ label: "Remove it for me", outcome: "The number is removed from the message." }, { label: "I think this is wrong", outcome: "Reported to Security for review." }] },
];
