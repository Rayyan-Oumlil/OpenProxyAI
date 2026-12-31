import type { Tone } from "../../components/screen/Chip";

export const INCIDENTS_PATH = "/api/v1/dlp/incidents";

export type IncidentState = "open" | "review" | "closed" | "false_positive";
export type IncidentAction = "monitor" | "warn" | "mask" | "block";

export interface Incident {
  id: string;
  log_id: string | null;
  rule_name: string;
  person: string | null;
  channel: string;
  severity: string;
  action_taken: IncidentAction;
  state: IncidentState;
  excerpt_masked: string;
  note: string | null;
  created_at: string;
}

export type IncidentPage = { items: Incident[]; total: number };

export const INCIDENT_STATE: Record<IncidentState, { text: string; tone: Tone }> = {
  open: { text: "Open", tone: "soft" },
  review: { text: "In review", tone: "warn" },
  closed: { text: "Closed", tone: "neutral" },
  false_positive: { text: "False alarm", tone: "neutral" },
};

export const INCIDENT_ACTION: Record<IncidentAction, { text: string; tone: Tone }> = {
  block: { text: "Stopped", tone: "err" },
  mask: { text: "Masked", tone: "warn" },
  warn: { text: "Warned", tone: "warn" },
  monitor: { text: "Recorded", tone: "soft" },
};
