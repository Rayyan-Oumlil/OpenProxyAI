export type ModuleStatus = "available" | "in_progress" | "planned";

export interface CatalogEntry {
  key: string;
  status: ModuleStatus;
  summary: string;
}

export const STATUS_LABELS: Record<ModuleStatus, string> = { available: "Available", in_progress: "In progress", planned: "Planned" };

/** The eight modules, with what each really does today. Keep the status in step with backend/app/modules.py. */
export const CATALOG: CatalogEntry[] = [
  { key: "governance", status: "available", summary: "See who uses which models, what it costs, and query usage." },
  { key: "dlp", status: "in_progress", summary: "Refuse requests that break policy and add your own checks." },
  { key: "observability", status: "available", summary: "Follow requests, errors and latency across providers." },
  { key: "conversation_intelligence", status: "in_progress", summary: "Score answers with ratings, evaluators and an LLM judge." },
  { key: "knowledge_foundry", status: "in_progress", summary: "Build datasets from real requests." },
  { key: "assurance", status: "in_progress", summary: "Test models and prompts before they reach users." },
  { key: "aidr", status: "planned", summary: "Detect abnormal behavior and security incidents, and respond." },
  { key: "ai_factory", status: "in_progress", summary: "Let business teams build assistants on company documents." },
];
