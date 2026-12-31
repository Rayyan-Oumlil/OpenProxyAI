/**
 * The routes drawn from a screen definition. Kept apart from the screens themselves so the router can list them
 * without loading them.
 */
export const SCREEN_PATHS = [
  "ai-apps",
  "access-rules",
  "employee-view",
  "protected-content",
  "rag-protection",
  "data-discovery",
  "review-queue",
  "user-context",
  "approvals",
  "agents",
  "alert-rules",
  "investigate",
  "security-tests",
  "p/aidr",
  "cases",
  "cases/:id",
  "baselines",
  "p/ai_factory",
  "assistants/new",
  "knowledge-sources",
  "assistants/builder",
  "assistants/release-check",
  "assistants/publish",
  "assistants/live",
] as const;
