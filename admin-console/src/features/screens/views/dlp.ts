import { toast } from "sonner";

import { EMPLOYEE_NOTICES, type EmployeeNotice } from "../../../sample-data/dlp";
import { defineScreen } from "../define";
import { type ScreenAction } from "../types";

const LEVEL: Record<EmployeeNotice["level"], { text: string; tone: "soft" | "warn" | "err" }> = {
  nudge: { text: "Nudge", tone: "soft" },
  warning: { text: "Warning", tone: "warn" },
  reason: { text: "Reason needed", tone: "warn" },
  blocked: { text: "Blocked", tone: "err" },
};
const noticeAction = ({ label, outcome, to }: EmployeeNotice["actions"][number]): ScreenAction =>
  to ? { label, to } : { label, run: () => void toast.success(outcome) };

export const employeeView = defineScreen("employee-view", EMPLOYEE_NOTICES, (notices) => ({
  title: "What employees see",
  description: "Four ways the browser extension speaks to someone, from gentlest to firmest.",
  actions: [{ label: "Edit the rules", to: "/rules" }],
  blocks: [{ kind: "cards", cards: notices.map((n) => ({ title: n.title, chip: LEVEL[n.level], lines: n.lines, actions: n.actions.map(noticeAction) })) }],
}));
