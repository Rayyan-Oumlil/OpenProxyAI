export const DETECTIONS_PATH = "/api/v1/detections";
export const CASES_PATH = "/api/v1/cases";

export type Alert = {
  id: string;
  kind: string;
  severity: "low" | "medium" | "high";
  subject_type: "api_key" | "user" | "agent";
  subject_id: string;
  subject_name: string;
  evidence: { count?: number; minutes?: number; usual_per_hour?: number; tool?: string; network?: string };
  case_id: string | null;
  created_at: string;
};

export function describeAlert({ kind, evidence }: Alert): string {
  if (kind === "repeated_blocks") return `${evidence.count} requests stopped in ${evidence.minutes} minutes`;
  if (kind === "unusual_volume") return `${evidence.count} requests in an hour, usually ${evidence.usual_per_hour}`;
  if (kind === "new_tool") return `First use of the tool ${evidence.tool}`;
  if (kind === "new_network") return `Used from a new network, ${evidence.network}`;
  return kind;
}

export const moment = (at: string) => at.slice(0, 16).replace("T", " ");
